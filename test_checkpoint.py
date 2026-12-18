import copy,json,tempfile,unittest
from pathlib import Path
from daily import checkpoint,priority
class CheckpointTests(unittest.TestCase):
 def test_progress_survives_restart(self):
  old={'id':'1','date':'2026-12-12','status':'final','boxValid':True,'appearances':[{'H':2}]}
  new={'id':'2','date':'2026-12-13','status':'final','boxValid':True,'appearances':[{'H':3}]}
  pending={'id':'3','date':'2026-12-13','status':'final','boxValid':False,'appearances':[]}
  games={'1':{**old,'boxValid':False,'appearances':[],'previous':old},'2':new,'3':pending};before=copy.deepcopy(games)
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'daily.json';checkpoint(path,{},games,'now',['2'],[])
   saved=json.loads(path.read_text())
   self.assertEqual(saved['games'][0],old);self.assertEqual(saved['games'][1],new)
   self.assertEqual(saved['updateStatus']['pendingGames'],['3']);self.assertTrue(saved['updateStatus']['inProgress'])
   self.assertEqual(games,before);self.assertFalse(path.with_suffix('.tmp').exists())
   checkpoint(path,saved,games,'later',[],['403'],complete=True);again=json.loads(path.read_text())
   self.assertEqual(again['games'],saved['games']);self.assertEqual(again['updateStatus']['lastSuccessAt'],'now');self.assertTrue(again['updateStatus']['partial'])
 def test_missing_recent_first(self):
  games=[('old',{'date':'2026-12-10','boxValid':False}),('saved',{'date':'2026-12-14','previous':{'boxValid':True}}),('new',{'date':'2026-12-13','boxValid':False})]
  self.assertEqual([x[0] for x in sorted(games,key=priority)],['new','old','saved'])
 def test_complete(self):
  with tempfile.TemporaryDirectory() as d:
   result=checkpoint(Path(d)/'daily.json',{}, {},'now',[],[],complete=True)
   self.assertFalse(result['updateStatus']['partial']);self.assertFalse(result['updateStatus']['inProgress'])
class RetryTests(unittest.TestCase):
 def test_night(self):
  from datetime import datetime
  from daily import night,plan,missing,discrepancies
  now=datetime.fromisoformat
  day='2026-12-18'
  self.assertEqual(night(now('2026-12-18T22:59-05:00')),'2026-12-17')
  self.assertEqual(night(now('2026-07-17T03:00+00:00')),'2026-07-16')
  calendar=[dict(id=str(i),date=day,status='final',boxValid=True,appearances=[]) for i in range(3)]
  data={'season':'2026-2027','calendarThrough':day,'games':copy.deepcopy(calendar)}
  archive={'records':[]}
  def check(t):return plan(data,now(t),True,calendar,archive)
  data['games'].pop()
  self.assertEqual(check('2026-12-18T22:30-05:00')[1:],(False,False))
  for t in ['2026-12-18T23:00-05:00','2026-12-18T23:30-05:00','2026-12-19T00:00-05:00','2026-12-19T15:30-05:00']:
   self.assertEqual(check(t),(day,True,True))
  data['games'].append(calendar[-1])
  t='2026-12-19T00:30-05:00'
  self.assertEqual(check(t),(day,False,False))
  data['updateStatus']={'partial':True}
  self.assertTrue(check(t)[1])
  data['updateStatus']['partial']=False
  archive['updateStatus']={'partial':True}
  self.assertTrue(check(t)[2])
  archive['updateStatus']['partial']=False
  data['games'][0]['appearances']=[dict(playerId='yoel-yanqui',team='BOE',batting={'HR':4})]
  archive['records']=[dict(playerId='yoel-yanqui',season=data['season'],team='BOE',phase='all-rounds',batting={'HR':'3','G':'1'})]
  self.assertEqual(check(t),(day,True,True))
  archive['records'][0]['batting']['HR']='4'
  self.assertEqual(check(t),(day,False,False))
  self.assertEqual(check('2026-12-19T23:00-05:00'),(day,False,False))
  data['games'][1]['boxValid']=False
  self.assertEqual(missing(data['games'],day),['1'])
  self.assertTrue(check(t)[1])

if __name__=='__main__':unittest.main()
