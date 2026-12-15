import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
from side_turn import ORIGINAL,UTURN,SOURCE,FIRST,THROUGH,NODE,review

class Restriction(unittest.TestCase):
    def setUp(self):
        self.edge={(SOURCE,k) for k in ORIGINAL}
        self.default=self.edge|{(SOURCE,UTURN)}
        self.active=self.edge|{(THROUGH,FIRST)}
        self.actions={'OPEN':384,'RETURN_WITHDRAW':448}
        self.entries=[dict(entry_lane=THROUGH,phase='borrowed',linked=1)]
        self.journal=[]
        for t,ev,on in ((0,'BASE',0),(384,'ON',1),(416,'SAMPLE',1),(448,'SAMPLE',1),(448,'OFF',0)):
            self.journal.append(dict(tick=t,node=NODE,event=ev,owned=on*4,source=SOURCE,targets=on*4,
                borrow=FIRST,connected=on,into_loan=0,uturn_rule=0))

    def score(self):
        return review(self.journal,self.actions,self.default,self.active,self.default,self.entries)

    def test_success(self):
        v=self.score()
        self.assertTrue(v['verified'])
        self.assertEqual(v['scans'],2)
        self.assertFalse(v['explicit_side_uturn_during'])

    def test_unauthorized(self):
        self.entries.append(dict(entry_lane=SOURCE,phase='borrowed',linked=1))
        self.assertFalse(self.score()['verified'])
        self.entries.pop()
        self.active.add((SOURCE,FIRST))
        self.assertFalse(self.score()['verified'])

    def test_unknown_or_no_movement(self):
        self.entries=[]
        self.assertFalse(self.score()['verified'])
        self.entries=[dict(entry_lane=0,phase='borrowed',linked=1)]
        self.assertFalse(self.score()['verified'])

    def test_clipped_turns(self):
        self.active.remove((SOURCE,min(ORIGINAL)))
        self.assertFalse(self.score()['snapshot_passed'])
        self.default.remove((SOURCE,UTURN))
        with self.assertRaisesRegex(ValueError,'Changed default'):self.score()

    def test_missing_sample(self):
        self.journal.pop(2)
        with self.assertRaisesRegex(ValueError,'coverage'):self.score()

    def test_rule_change_or_failed_restore(self):
        self.journal[1]['uturn_rule']=1
        with self.assertRaises(ValueError):self.score()
        self.journal[1]['uturn_rule']=0
        self.journal[-1]['owned']=1
        with self.assertRaises(ValueError):self.score()
