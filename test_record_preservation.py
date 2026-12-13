import copy,json,unittest
from pathlib import Path
from compile import compile_data,preserve_reviewed_rows
from daily import parse_panels
ROOT=Path(__file__).parent
class Recovery(unittest.TestCase):
 def test_harold_identity_and_preservation(self):
  source=json.loads((ROOT/'source.json').read_text());data=compile_data(source)
  rows=[r for r in data['records'] if r['playerId']=='harold-vazquez']
  self.assertEqual(len(rows),1);self.assertEqual(rows[0]['batting']['AB'],'10');self.assertEqual(rows[0]['batting']['H'],'1')
  table=next(t for t in source['tables'] if t['season']=='2026-2027' and t['kind']=='batting')
  fresh=copy.deepcopy(table);fresh['rows']=[r for r in fresh['rows'] if r[0].replace('\n',' ')!='VASQUEZ Harol']
  preserve_reviewed_rows(fresh,table,source['players'])
  self.assertTrue(any('VASQUEZ' in r[0] for r in fresh['rows']))
  self.assertEqual(len(fresh['rows']),len(table['rows']))
  preserve_reviewed_rows(fresh,table,source['players']);self.assertEqual(len(fresh['rows']),len(table['rows']))
 def test_december12_totals_and_namesakes(self):
  evidence=json.loads((ROOT/'recovery-evidence.json').read_text());daily=json.loads((ROOT/'daily.json').read_text());players=json.loads((ROOT/'registry.json').read_text())
  lines=[]
  for g in daily['games']:
   if g['date']!='2026-12-12':continue
   got=parse_panels(evidence['games'][g['id']]['panels'],g,players);lines+=got
   self.assertEqual(got,g['appearances'])
  self.assertEqual(len(lines),9)
  self.assertFalse(any(a['playerId']=='harold-vazquez' for a in lines))
  self.assertEqual(next(a for a in lines if a['playerId']=='yoel-yanqui')['batting']['2B'],2)
  self.assertEqual(next(a for a in lines if a['playerId']=='jairo-pomares')['batting']['CS'],1)
  self.assertEqual(next(a for a in lines if a['playerId']=='yasiel-gonzalez')['batting']['HBP'],1)
if __name__=='__main__':unittest.main()
