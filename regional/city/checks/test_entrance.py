import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
from entrance import edge_at_entry,describe

class Entrance(unittest.TestCase):
    def setUp(self):
        self.track=[(32,6,15),(40,1,9),(48,1,9),(56,1,10)]
    def match(self,track,t=52,window=448):
        return edge_at_entry(track,t,1,{(6,15)},window)

    def test_brackets(self):
        self.assertEqual(self.match(self.track),(32,6,15,40,9))
        self.assertEqual(self.match(self.track,40,8),(32,6,15,40,9))
        for row in ((24,6,15),(32,6,10),(32,1,15)):
            self.assertIsNone(self.match([row,*self.track[1:]]))
        self.assertIsNone(self.match(self.track,t=39))
        self.assertIsNone(self.match(self.track,52,19))

    def test_last_inlet(self):
        second=[(120,6,15),(128,1,10)]
        self.assertEqual(self.match(self.track+second,180),(120,6,15,128,10))
        self.assertEqual(self.match(self.track+second,110),self.match(self.track))
        self.assertIsNone(self.match([(32,6,15),(40,1,0)]))

    def test_counterfactual_is_flagged(self):
        entries=[dict(candidate_link=c,transition_after_open=1,first_seen_after_open=1,used_slot=int(c=='Default'))
                 for c in ('Default','Relaxed','none','unresolved')]
        d=describe(entries,'off','action')
        self.assertEqual((d['direct'],d['no_direct'],d['unresolved']),(2,1,1))
        self.assertIsNone(d['entered_on_loan_slot'])
        self.assertEqual(describe(entries,'action','action')['entered_on_loan_slot'],1)
