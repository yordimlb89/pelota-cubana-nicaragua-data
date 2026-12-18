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
  from daily import night,plan,missing
  now=lambda s:datetime.fromisoformat(s)
  day='2026-12-16'
  self.assertEqual(night(now('2026-12-16T23:29-05:00')),'2026-12-15')
  self.assertEqual(night(now('2026-07-17T03:30+00:00')),'2026-07-16')
  data={'calendarThrough':day,'games':[dict(id=str(i),date=day,status='final',boxValid=True) for i in range(3)]}
  for t in ['2026-12-16T23:30-05:00','2026-12-17T00:00-05:00','2026-12-17T15:30-05:00']:
   self.assertEqual(plan(data,now(t),True)[:2],(day,False))
  self.assertTrue(plan(data,now('2026-12-17T23:30-05:00'),True)[1])
  t=now('2026-12-17T00:30-05:00')
  self.assertTrue(plan(dict(data,calendarThrough='2026-12-15'),t,True)[1])
  self.assertTrue(plan(dict(data,games=[]),t,True)[1])
  data['games'][2].update(status='scheduled',boxValid=False)
  self.assertEqual(missing(data['games'],day),['2'])
  self.assertTrue(plan(data,t,True)[1])
  data['games'][2].update(status='final')
  self.assertTrue(plan(data,t,True)[1])
  self.assertTrue(plan(data,now('2026-12-17T23:30-05:00'),True)[1])

 def test_evening_and_recovery(self):
  from daily import plan
  from datetime import datetime
  day='2026-12-18'
  now=datetime.fromisoformat(day+'T22:00-05:00')
  data={'calendarThrough':day,'games':[dict(id='1',date=day,status='final',boxValid=True)]}
  self.assertEqual(plan(data,now,True)[:2],(day,False))
  data['updateStatus']={'partial':True,'errors':['APBN HTTP 403']}
  self.assertEqual(plan(data,now,True),(day,True,True))
  data['games'].append(dict(id='2',date=day,status='scheduled',boxValid=False))
  self.assertEqual(plan(data,datetime.fromisoformat('2026-12-19T02:00-05:00'),True),(day,True,True))

if __name__=='__main__':unittest.main()
