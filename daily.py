"""Official APBN per-game adapter. Never derives games from cumulative differences."""
import os,copy,json,re,unicodedata
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from html.parser import HTMLParser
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
     for metric in ['2B','3B','HR','SB','CS','HBP','SF','SH']:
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
def schedule_games(html,season,stamp,today):
 class Payload(HTMLParser):
  games=None
  def handle_starttag(self,tag,attrs):
   for key,value in attrs:
    if key=='data-page':self.games=json.loads(value).get('props',{}).get('games')
 parser=Payload();parser.feed(html)
 if not isinstance(parser.games,list) or not parser.games:raise ValueError('Missing official calendar payload')
 result=[];seen=set()
 for raw in parser.games:
  day=str(raw.get('start_date') or raw.get('start',''))[:10]
  datetime.strptime(day,'%Y-%m-%d')
  if day<'2026-12-03' or day>today.isoformat():continue
  id=str(raw['id'])
  if id in seen:raise ValueError('Duplicate calendar game '+id)
  seen.add(id)
  final=bool(re.fullmatch(r'F(?:/\d+)?',str(raw.get('gamestatustext','')).strip()))
  result.append(dict(id=id,date=day,season=season,away=raw['awayioc'],home=raw['homeioc'],awayScore=int(raw['awayruns']) if final else None,homeScore=int(raw['homeruns']) if final else None,status='final' if final else 'scheduled',sourceStatus='pending',url=BASE+'/box-score/'+id,verifiedAt=stamp,boxValid=False,appearances=[]))
 return result

def night(now):
 local=now.astimezone(ZoneInfo('America/New_York'))
 return (local.date()-timedelta(days=int((local.hour,local.minute)<(23,0)))).isoformat()

def missing(games,through):
 return [g['id'] for g in games if g['date']<=through and not (g['status']=='final' and g.get('boxValid'))]

def discrepancies(data,archive):
 totals={}
 for g in data['games']:
  if not g.get('boxValid'):continue
  for a in g['appearances']:
   for k in ('batting','pitching'):
    if k not in a:continue
    line=totals.setdefault((a['playerId'],a['team'],k),{})
    def add(field,v):line[field]=line.get(field,0)+v
    add('G' if k=='batting' else 'APP',1)
    for field,v in a[k].items():
     if field=='IP':
      ip,_,outs=str(v).partition('.')
      add('outs',int(ip)*3+int(outs or 0))
     else:add(field,int(v))
    if k=='pitching':
     for field in ('W','L','SV'):add(field,int(a.get('decision')==field[0]))
 records={(r['playerId'],r['team'],k):r for r in archive['records'] if r['season']==data['season'] and r['phase']=='all-rounds' for k in ('batting','pitching') if k in r}
 issues=[]
 for key in sorted(totals.keys()|records.keys()):
  if key not in totals or key not in records:
   issues.append('/'.join(key)+' missing');continue
  r=records[key]
  for field,n in totals[key].items():
   actual=r.get('pitchingOuts') if field=='outs' else r[key[2]].get(field)
   if str(actual)!=str(n):issues.append(f"{key[0]} {field}: {actual} vs {n}")
 return issues

def plan(data,now,scheduled,calendar=None,archive=None):
 cutoff=night(now)
 if not scheduled:return cutoff,True,True
 if calendar is None:
  calendar=schedule_games((ROOT/'schedule-source.html').read_text(),data['season'],'',datetime.fromisoformat(cutoff).date())
 dates={g['date'] for g in calendar+data['games'] if g['date']<=cutoff}
 if not dates:return cutoff,False,False
 target=max(dates)
 if archive is None:archive=json.loads((ROOT/'data.json').read_text())
 saved={g['id'] for g in data['games'] if g.get('boxValid')}
 due=(data.get('calendarThrough','')<target or
      any(g['date']<=target and g['id'] not in saved for g in calendar) or
      bool(missing(data['games'],target)) or
      data.get('updateStatus',{}).get('partial',False) or
      archive.get('updateStatus',{}).get('partial',False) or
      bool(discrepancies(data,archive)))
 return target,due,due

def checkpoint(path,data,games,stamp,success,errors,complete=False):
 # Snapshot without mutating pending replacements; never discard a verified box.
 saved=[]
 for game in games.values():
  game=copy.deepcopy(game);prior=game.pop('previous',None)
  if not game.get('boxValid') and prior and prior.get('boxValid'):game=prior
  saved.append(game)
 pending=missing(saved,data.get('retryThrough','9999-12-31'))
 partial=bool(errors or pending or not complete)
 payload={**data,'games':saved,'reviewedAt':stamp,'updateStatus':{
  'lastAttemptAt':stamp,'lastSuccessAt':stamp if success else data.get('updateStatus',{}).get('lastSuccessAt'),
  'partial':partial,'inProgress':not complete,'pendingGames':pending,
  'message':'Consulta APBN incompleta; se conservan las planillas verificadas.' if partial else 'Planillas consultadas y validadas automáticamente.',
  'errors':list(errors),'verifiedGames':list(success)}}
 temp=path.with_suffix('.tmp')
 temp.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':'))+'\n')
 temp.replace(path)
 return payload

def priority(item):
 game=item[1];prior=game.get('previous') or game
 # Missing games first; newest first, then recheck previously saved boxes.
 return (bool(prior.get('boxValid')),-int(game['date'].replace('-','')))

def run():
 from playwright.sync_api import sync_playwright
 path=ROOT/'daily.json';data=json.loads(path.read_text());players=json.loads((ROOT/'registry.json').read_text());games={g['id']:g for g in data['games']};errors=[];success=[]
 now=datetime.now(ZoneInfo('America/Managua'));stamp=now.isoformat();today=now.date()
 target=os.environ.get('NICA_TARGET') or today.isoformat()
 data['retryThrough']=target
 first=data.get('calendarThrough','')<target or data.get('updateStatus',{}).get('partial',False) or bool(discrepancies(data,json.loads((ROOT/'data.json').read_text())))
 with sync_playwright() as p:
  browser=p.chromium.launch();page=browser.new_page(timezone_id='America/Managua',locale='en-US')
  try:
   response=page.goto(BASE,wait_until='domcontentloaded',timeout=60000)
   if not response or response.status>=400:raise ValueError('APBN HTTP '+str(response.status if response else None))
   # Read the official server-rendered calendar rather than brittle date controls.
   calendar=schedule_games(page.content(),data['season'],stamp,today)
   if not calendar or not any(g['date']==target for g in calendar) and any(g['date']==target for g in games.values()):raise ValueError('Empty APBN calendar')
   for g in calendar:
    if g['date']>target:continue
    old=games.get(g['id'])
    if old and old.get('boxValid') and (g['status']!='final' or
       (os.environ.get('NICA_TARGET') and not ((first and old.get('sourceStatus')=='unofficial') or (old['awayScore'],old['homeScore'])!=(g['awayScore'],g['homeScore'])))):continue
    if old and old['status']=='final' and g['status']!='final':continue
    g['previous']=old;games[g['id']]=g
   data['calendarThrough']=target
  except Exception as e:errors.append(str(e))
  try:
   checkpoint(path,data,games,stamp,success,errors)
   for id,g in sorted(games.items(),key=priority):
    if g['date']>target or g['status']!='final' or g.get('boxValid'):continue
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
    checkpoint(path,data,games,stamp,success,errors)
  except Exception as e:errors.append(str(e))
  browser.close()
 data=checkpoint(path,data,games,stamp,success,errors,complete=True)
 print(json.dumps(data['updateStatus'],ensure_ascii=False));return data['updateStatus']['partial']
if __name__=='__main__':
 if os.environ.get('NICA_PLAN'):
  event=os.environ.get('GITHUB_EVENT_NAME')
  now=datetime.now(ZoneInfo('America/New_York'))
  # A dated editorial request can refresh a finished matinee before the nightly run.
  # Never apply a stale request to another day's schedule.
  request=''
  if event=='push' and os.environ.get('GITHUB_EVENT_PATH'):
   payload=json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
   request=(payload.get('head_commit') or {}).get('message','').split(' ',1)[0]
  if request=='[APBN-'+now.date().isoformat()+']':
   target,due,tables=now.date().isoformat(),True,True
  else:
   target,due,tables=plan(json.loads((ROOT/'daily.json').read_text()),now,event!='workflow_dispatch')
  print('target='+target)
  print('daily='+str(due).lower())
  print('tables='+str(tables).lower())
 else:raise SystemExit(run())


