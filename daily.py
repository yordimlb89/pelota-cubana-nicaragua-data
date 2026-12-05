"""Official APBN per-game adapter. Never derives games from cumulative differences."""
import json,re,unicodedata
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).parent
BASE='https://www.laprofesionalapbn.com.ni/es/events/xxii-campeonato-claro-de-beisbol-nicaragueense-2026-2027/schedule-and-results'
def norm(s):return ' '.join(''.join(c for c in unicodedata.normalize('NFD',s) if not unicodedata.combining(c)).upper().replace(',','').split())
def parse_panels(panels,game,players):
 aliases={}
 for p in players:
  for name in p['aliases']+[p['name']]:
   key=norm(name)
   if key in aliases and aliases[key]['id']!=p['id']:raise ValueError('Ambiguous identity '+name)
   aliases[key]=p
 if len(panels)!=2:raise ValueError('Missing team panels')
 appearances={};totals=[]
 for i,panel in enumerate(panels):
  if len(panel['tables'])!=2:raise ValueError('Missing batting/pitching table')
  total={};team=[game['away'],game['home']][i]
  for kind,table in zip(['batting','pitching'],panel['tables']):
   headers=[x.upper().strip() for x in table[0]]
   expected=['AB','R','H','RBI','BB','SO','AVG','OPS'] if kind=='batting' else ['IP','H','R','ER','BB','SO','ERA']
   if headers[2:]!=expected:raise ValueError('Table schema changed '+str(headers))
   rows=table[1:-1];last=table[-1]
   if last[0] not in ['Totales','Totals']:raise ValueError('Missing team totals')
   total[kind]={k:float(v) for k,v in zip(headers[2:],last[2:]) if v and k not in ['AVG','OPS','ERA']}
   for k in (['AB','R','H','RBI','BB','SO'] if kind=='batting' else ['H','R','ER','BB','SO']):
    j=headers.index(k)
    if sum(int(row[j]) for row in rows)!=int(last[j]):raise ValueError('Player/team mismatch '+k)
   for row in rows:
    if len(row)!=len(headers):raise ValueError('Incomplete row')
    name=re.sub(r'\s+(?:\([WLSH]\)|(?:[123]B|SS|CF|LF|RF|DH|PH|PR|C|P)(?:/(?:[123]B|SS|CF|LF|RF|DH|PH|PR|C|P))*)$','',re.sub(r'\s+',' ',row[1]).strip())
    person=aliases.get(norm(name))
    if not person:continue
    line=appearances.setdefault(person['id'],{'playerId':person['id'],'name':person['name'],'team':team})
    if line['team']!=team or kind in line:raise ValueError('Duplicate player in boxscore')
    stats={k:(v if k=='IP' else int(v)) for k,v in zip(headers[2:],row[2:]) if k not in ['AVG','OPS','ERA']}
    if kind=='pitching':
     if not re.fullmatch(r'\d+(?:\.[012])?',str(stats['IP'])):raise ValueError('Invalid innings')
     if stats['ER']>stats['R']:raise ValueError('Invalid earned runs')
     decision=re.search(r'\(([WLS])\)',row[1]);line['decision']=decision[1] if decision else ''
    elif stats['H']>stats['AB']:raise ValueError('Hits exceed at bats')
    if kind=='batting':
     for metric in ['2B','3B','HR','SB']:
      stats[metric]=0
      for entry in panel['text'].splitlines():
       if re.match(r'^'+re.escape(metric)+r'\s*:',entry.strip()):
        for count,who in re.findall(r'\((\d+)\)\s*([^;]+)',entry.split(':',1)[1]):
         if norm(who)==norm(name):stats[metric]=int(count)
    line[kind]=stats
  totals.append(total)
 for i in range(2):
  own=totals[i]['batting'];opponent=totals[1-i]['pitching']
  if own['R']!=[game['awayScore'],game['homeScore']][i] or own['R']!=opponent['R'] or own['H']!=opponent['H']:raise ValueError('Score/boxscore mismatch')
 return list(appearances.values())
def run():
 path=ROOT/'daily.json';data=json.loads(path.read_text());players=json.loads((ROOT/'registry.json').read_text());games={g['id']:g for g in data['games']};errors=[];success=[]
 now=datetime.now(ZoneInfo('America/Managua'));stamp=now.isoformat();today=now.date()
 with sync_playwright() as p:
  browser=p.chromium.launch();page=browser.new_page(timezone_id='America/Managua',locale='en-US')
  try:
   response=page.goto(BASE,wait_until='domcontentloaded',timeout=60000)
   if not response or response.status>=400:raise ValueError('APBN HTTP '+str(response.status if response else None))
   page.get_by_role('spinbutton').first.wait_for(timeout=30000)
   # Calendar date buttons are observed controls; each actual link supplies the game identity.
   for offset in range(6,-1,-1):
    day=today-timedelta(days=offset)
    if day.isoformat()<'2026-12-03':continue
    page.get_by_role('spinbutton').first.click()
    button=page.get_by_role('button',name=f'{day.strftime("%B")} {day.day}, {day.year}',exact=True)
    if button.count()==0:
     # Last seven days can cross one month boundary; use the visible calendar controls.
     page.get_by_role('button',name='›' if day.month==today.month else '‹',exact=True).click()
    if button.count()!=1:raise ValueError('Calendar date unavailable '+day.isoformat())
    if not button.is_enabled():
     page.get_by_role('spinbutton').first.press('Escape');continue
    button.click();page.wait_for_timeout(300)
    links=page.locator('a[href*="/box-score/"]').evaluate_all('(links)=>links.map(a=>({url:a.href,text:a.innerText}))')
    grouped={}
    for l in links:grouped.setdefault(l['url'],[]).append(l['text'])
    for url,texts in grouped.items():
     text='\n'.join(texts);match=re.search(r'VISITOR\s+([A-Z]{3}).*?(\d+)\s*:\s*(\d+)\s+HOME\s+([A-Z]{3})',text,re.S)
     if not match:raise ValueError('Unrecognized schedule card')
     # Refuse to assign stale card results to another date.
     if f'{day.month}/{day.day}/{day.year},' not in text:raise ValueError('Schedule date did not change')
     id=url.rsplit('/',1)[-1];old=games.get(id);final='Final' in texts
     if old and old.get('boxValid') and not final:continue
     games[id]={'id':id,'date':day.isoformat(),'season':data['season'],'away':match[1],'home':match[4],'awayScore':int(match[2]) if final else None,'homeScore':int(match[3]) if final else None,'status':'final' if final else 'scheduled','sourceStatus':'pending','url':url,'verifiedAt':stamp,'boxValid':False,'appearances':[],'previous':old}
   for id,g in list(games.items()):
    if g['status']!='final' or (g.get('boxValid') and g['date']<(today-timedelta(days=6)).isoformat()):continue
    prior=g.pop('previous',None) or (g.copy() if g.get('boxValid') else None)
    try:
     response=page.goto(g['url'],wait_until='domcontentloaded',timeout=60000)
     if not response or response.status>=400:raise ValueError('Boxscore HTTP '+str(response.status if response else None))
     page.locator('[id^="panel:"] table').first.wait_for(timeout=30000)
     panels=page.locator('[id^="panel:"]').evaluate_all('(panels)=>panels.slice(0,2).map(p=>({text:p.innerText,tables:[...p.querySelectorAll("table")].map(t=>[...t.querySelectorAll("tr")].map(r=>[...r.querySelectorAll("td,th")].map(c=>c.innerText.trim())))}))')
     lines=parse_panels(panels,g,players);g.update(appearances=lines,boxValid=True,verifiedAt=stamp,sourceStatus='unofficial' if 'UNOFFICIAL' in page.locator('body').inner_text().upper() else 'official');success.append(id)
    except Exception as e:
     errors.append(f'{id}: {e}')
     if prior and prior.get('boxValid'):games[id]=prior
  except Exception as e:errors.append(str(e))
  browser.close()
 for id,g in list(games.items()):
  prior=g.pop('previous',None)
  if not g.get('boxValid') and prior and prior.get('boxValid'):games[id]=prior
 data.update(games=list(games.values()),reviewedAt=stamp,updateStatus={'lastAttemptAt':stamp,'lastSuccessAt':stamp if success else data['updateStatus'].get('lastSuccessAt'),'partial':bool(errors),'message':'Consulta APBN incompleta; se conservan las planillas verificadas. '+('; '.join(errors)[:240]) if errors else 'Planillas consultadas y validadas automáticamente.','errors':errors,'verifiedGames':success})
 path.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n');print(json.dumps(data['updateStatus'],ensure_ascii=False));return bool(errors)
if __name__=='__main__':raise SystemExit(run())
