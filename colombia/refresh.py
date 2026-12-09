#!/usr/bin/env python3
"""Deterministic Colombia regular-season snapshot. Exact IDs; retain last good rows on failures."""
import json,re,html,urllib.request,datetime,os,sys
from pathlib import Path
BASE='https://www.baseball-reference.com'
TEAMS={'dcf89d6f':'Caimanes de Barranquilla','50b6ac05':'Vaqueros de Montería','9e549f8d':'Toros de Sincelejo','8f0f45e8':'Tigres de Cartagena','439a04be':'Leones de Barranquilla'}
# Biography override: Cubalite explicitly identifies Tamayo as Havana-born (1999-05-03).
OVERRIDES={'tamayo000ama':'Amaury Tamayo','urruti000hen':'Henry Urrutia'}
MAP={'batting_avg':'AVG','onbase_perc':'OBP','slugging_perc':'SLG','onbase_plus_slugging':'OPS','earned_run_avg':'ERA','whip':'WHIP','batters_faced':'BF'}
FIELDS=set('G PA AB R H 2B 3B HR RBI SB CS BB SO TB GIDP HBP SH SF IBB W L GS GF CG SHO SV IP ER BK WP BF AVG OBP SLG OPS ERA WHIP'.split())
def text(s):return html.unescape(re.sub('<[^>]*>','',s)).strip()
def tables(s):return {m[0]:m[1] for m in re.findall(r'<table\b[^>]*\bid="([^"]+)"[^>]*>(.*?)</table>',s,re.S)}
def rows(s):
 for raw in re.findall(r'<tr\b[^>]*>(.*?)</tr>',s,re.S):
  yield {k:text(v) for k,v in re.findall(r'<t[dh]\b[^>]*data-stat="([^"]+)"[^>]*>(.*?)</t[dh]>',raw,re.S)},raw

def stats(d):return {MAP.get(k,k):v or None for k,v in d.items() if MAP.get(k,k) in FIELDS}
def validate(s,kind):
 for k,v in s.items():
  if v is not None and (not re.fullmatch(r'\d*(?:\.\d+)?',v) or float(v)<0):raise ValueError('Non-numeric '+k)
 if kind=='batting':
  if not all(s.get(k) is not None for k in ['G','AB','H']):raise ValueError('Missing batting counts')
  if int(s['H'])>int(s['AB']):raise ValueError('Hits exceed AB')
  if all(s.get(k) is not None for k in ['2B','3B','HR']) and sum(int(s[k]) for k in ['2B','3B','HR'])>int(s['H']):raise ValueError('Extra-base hits exceed hits')
  if s.get('AVG') and int(s['AB']) and abs(float(s['AVG'])-int(s['H'])/int(s['AB']))>.00051:raise ValueError('AVG mismatch')
 else:
  if not re.fullmatch(r'\d+\.[012]',s.get('IP') or ''):raise ValueError('Invalid innings')
  outs=int(s['IP'].split('.')[0])*3+int(s['IP'][-1])
  if s.get('ERA') and s.get('ER') and outs and abs(float(s['ERA'])-int(s['ER'])*27/outs)>.011:raise ValueError('ERA mismatch')

def parse_team(body,tid):
 if not re.search(r'2026-27.*?'+TEAMS[tid].split(' de ')[0],body,re.S):raise ValueError('Wrong edition/team')
 tab=tables(body)
 if not all(k in tab for k in ['standard_roster','team_batting','team_pitching']):raise ValueError('Missing source tables')
 people={}
 for d,r in rows(tab['standard_roster']):
  m=re.search(r'player.fcgi\?id=([a-z0-9-]+)',r)
  if not m:continue
  pid=m[1]
  if not (d.get('birth_city','').endswith(', CU') or pid in OVERRIDES):continue
  if not re.fullmatch(r'202[67]-\d\d-\d\d',d.get('dateLast','')):continue
  people[pid]={'id':pid,'name':OVERRIDES.get(pid,d['player']),'aliases':[],'lastGame':d['dateLast'],'birthplace':d.get('birth_city') or 'La Habana, Cuba (biografía verificada)'}
 records={}
 for kind,key in [('batting','team_batting'),('pitching','team_pitching')]:
  for d,r in rows(tab[key]):
   m=re.search(r'player.fcgi\?id=([a-z0-9-]+)',r)
   if not m or m[1] not in people:continue
   pid=m[1];s=stats(d);validate(s,kind)
   if int(s.get('G') or 0)==0:continue
   record=records.setdefault(pid,{'playerId':pid,'year':2026,'season':'2026-2027','team':TEAMS[tid],'phase':'regular','coverage':'Acumulado al último juego registrado','cutoff':people[pid]['lastGame'],'sources':[BASE+'/register/team.cgi?id='+tid]})
   record[kind]=s
 return list(people.values()),list(records.values())

def refresh(path,cache=None):
 path=Path(path);old=json.loads(path.read_text()) if path.exists() else {'schema':1,'season':'2026-2027','players':[],'records':[]}
 out=json.loads(json.dumps(old));errors=[];succeeded=[];now=datetime.datetime.now(datetime.timezone.utc).isoformat()
 for tid,team in TEAMS.items():
  try:
   if cache:body=Path(cache,tid+'.html').read_text()
   else:
    req=urllib.request.Request(BASE+'/register/team.cgi?id='+tid,headers={'User-Agent':'PelotaCubanaStats/1.0 (daily baseball statistics research)'})
    with urllib.request.urlopen(req,timeout=30) as res:body=res.read().decode('utf-8')
   people,records=parse_team(body,tid)
   prior=[r for r in old['records'] if r['team']==team]
   # Never discard a previously documented player or regress the source cutoff.
   for r in prior:
    n=next((x for x in records if x['playerId']==r['playerId']),None)
    if n is None or n['cutoff']<r['cutoff']:raise ValueError('Regressive or incomplete source')
   out['records']=[r for r in out['records'] if r['team']!=team]+records
   ps={p['id']:p for p in out['players']};ps.update({p['id']:p for p in people});out['players']=list(ps.values());succeeded.append(team)
  except Exception as e:errors.append({'team':team,'error':str(e)})
 out['updateStatus']={'lastAttemptAt':now,'lastSuccessAt':now if not errors else old.get('updateStatus',{}).get('lastSuccessAt'),'partial':bool(errors),'checkedTeams':succeeded,'errors':errors}
 out['reviewedAt']=now;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'players':len(out['players']),'records':len(out['records']),'checked':len(succeeded),'errors':errors}))
 return not errors
if __name__=='__main__':sys.exit(0 if refresh(sys.argv[1] if len(sys.argv)>1 else 'colombia/current.json',os.environ.get('COLOMBIA_CACHE')) else 1)
