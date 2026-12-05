import unittest
from daily import parse_panels
class DailyTests(unittest.TestCase):
 def fixture(self):
  bh=['','','AB','R','H','RBI','BB','SO','AVG','OPS'];ph=['','','IP','H','R','ER','BB','SO','ERA']
  return [{'text':'2B :(1) ALONSO, Lazaro','tables':[[bh,['3','ALONSO\n\nLazaro 1B','3','1','2','1','0','1','.999','2.999'],['Totales','','3','1','2','1','0','1','','']],[ph,['1','OTHER Pitcher','9.0','1','0','0','0','3','5.00'],['Totales','','9','1','0','0','0','3','0.00']]]},{'text':'','tables':[[bh,['1','OTHER Batter CF','3','0','1','0','0','3','.999','2.999'],['Totales','','3','0','1','0','0','3','','']],[ph,['1','OTHER Pitcher','9.0','2','1','1','0','1','5.00'],['Totales','','9','2','1','1','0','1','0.00']]]}]
 def test_exact_identity_and_game_only(self):
  rows=parse_panels(self.fixture(),{'away':'GIG','home':'LEO','awayScore':1,'homeScore':0},[{'id':'lazaro-alonso','name':'Lázaro Alonso','aliases':['ALONSO Lazaro']}]);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['batting']['H'],2);self.assertEqual(rows[0]['batting']['2B'],1);self.assertNotIn('AVG',rows[0]['batting'])
 def test_reject_score_conflict(self):
  with self.assertRaises(ValueError):parse_panels(self.fixture(),{'away':'GIG','home':'LEO','awayScore':2,'homeScore':0},[])
 def test_reject_missing_player_row(self):
  p=self.fixture();p[0]['tables'][0][1][4]='1'
  with self.assertRaises(ValueError):parse_panels(p,{'away':'GIG','home':'LEO','awayScore':1,'homeScore':0},[])
 def test_no_fuzzy_merge(self):
  rows=parse_panels(self.fixture(),{'away':'GIG','home':'LEO','awayScore':1,'homeScore':0},[{'id':'different','name':'Lázaro Alonso Jr.','aliases':[]}]);self.assertEqual(rows,[])
if __name__=='__main__':unittest.main()
