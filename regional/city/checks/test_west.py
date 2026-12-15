import unittest
import sys
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/k) for k in ('road','.')]
from west import review,SOURCE,FIRST,OUTER,JUNCTION,ORDINARY

class InletTest(unittest.TestCase):
    def setUp(self):
        self.log=[dict(tick=t,event=ev,node=JUNCTION,source=SOURCE,loan=FIRST,owned=on,
            inner=on,outer=0,uturn=0,connected=on) for t,ev,on in [
            (0,'BASE',0),(128,'ON',1),(160,'SAMPLE',1),(192,'SAMPLE',1),(192,'OFF',0),
            (224,'DRAIN',0),(256,'DRAIN',0)]]
        a={(x,y) for x in (OUTER,SOURCE) for y in ORDINARY}
        self.graphs=[a,{(SOURCE,FIRST)}|{(OUTER,y) for y in ORDINARY},a.copy()]
        self.people=[dict(phase='borrowed',entry_lane=SOURCE,linked=1)]
    def validate(self):
        return review(self.log,dict(OPEN=128,ASK_RETURN=192,RETURN_WITHDRAW=256),self.graphs,self.people)
    def test_good(self):
        self.assertTrue(self.validate()['verified'])
    def test_old_turn(self):
        self.graphs[1].add((SOURCE,102673))
        self.assertFalse(self.validate()['verified'])
    def test_outer_edge(self):
        self.graphs[1].add((OUTER,FIRST))
        self.assertFalse(self.validate()['verified'])
    def test_empty(self):
        self.people.clear()
        self.assertFalse(self.validate()['verified'])
    def test_unresolved(self):
        self.people.append(dict(phase='borrowed',entry_lane=0,linked=0))
        self.assertFalse(self.validate()['verified'])
    def test_restore(self):
        self.graphs[-1].remove((OUTER,25061))
        with self.assertRaises(ValueError):self.validate()
    def test_late_release(self):
        self.log[4]['tick']=224
        with self.assertRaises(ValueError):self.validate()
    def test_drain_rule(self):
        self.log[6]['inner']=1
        with self.assertRaises(ValueError):self.validate()
    def test_changed_uturn(self):
        self.log[3]['uturn']=1
        with self.assertRaises(ValueError):self.validate()
