import unittest,json
from datetime import date
from html import escape
from daily import schedule_games
class ScheduleTests(unittest.TestCase):
 def payload(self,games):return '<div data-page="'+escape(json.dumps({'props':{'games':games}}),quote=True)+'"></div>'
 def game(self,**extra):return dict(id=12,start_date='2026-12-08 18:00:00',gamestatustext='F/7',awayioc='BOE',homeioc='TIG',awayruns=13,homeruns=3,**extra)
 def test_seven_inning_final(self):
  rows=schedule_games(self.payload([self.game()]),'2026-2027','now',date(2026,12,9));self.assertEqual(rows[0]['status'],'final');self.assertEqual(rows[0]['awayScore'],13)
 def test_scheduled_has_no_invented_zero_score(self):
  g=self.game();g['gamestatustext']='';r=schedule_games(self.payload([g]),'2026-2027','now',date(2026,12,9))[0];self.assertIsNone(r['awayScore']);self.assertFalse(r['boxValid'])
 def test_reject_missing_calendar(self):
  with self.assertRaises(ValueError):schedule_games('<html/>','2026-2027','now',date(2026,12,9))
 def test_reject_duplicate_game(self):
  with self.assertRaises(ValueError):schedule_games(self.payload([self.game(),self.game()]),'2026-2027','now',date(2026,12,9))
if __name__=='__main__':unittest.main()
