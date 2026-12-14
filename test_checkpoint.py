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
if __name__=='__main__':unittest.main()
