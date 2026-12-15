"""Sabotage checks for the search gate. Only fixtures, never a traffic measurement."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from admission import evaluate
class GateTest(unittest.TestCase):
    def setUp(self):
        self.strip=[dict(segment=k,slot=7) for k in (42,83,96,19)]
        self.probes=[dict(tick=832,selected=1,start=42,end=19,first=7,last=7,ready='0',failed='1',denials=3,segment=0,slot=0)]
        self.probes.extend(dict(tick=832,selected=0,start=42,end=19,first=2,last=2,ready='1',failed='0',
            denials=4,segment=r['segment'],slot=2) for r in self.strip)
        self.checks={t:dict(state=3,reservations=int(t<=864)) for t in range(832,929,32)}
        self.frames=[dict(tick=t,state='3',denials=4+(t-832)//32,units=s['reservations'],unit=15*s['reservations'],
            index=2,offset=13,segment=42,slot=7) for t,s in self.checks.items()]
    def verdict(self,complete=True):
        return evaluate(self.strip,self.probes,self.frames,self.checks,832,928,complete)
    def test_pass(self):
        x=self.verdict()
        self.assertTrue(x['verified'])
        self.assertEqual(x['later_search_edges_rejected'],3)
        self.assertEqual(x['start_bookings'],1)
    def test_new_bookings(self):
        for field in ('unit','index','offset'):
            with self.subTest(field=field):
                before=self.frames[1][field]
                self.frames[1][field]+=1
                self.assertFalse(self.verdict()['verified'])
                self.frames[1][field]=before
    def test_parallel_lane_closed(self):
        self.probes=self.probes[:2]
        self.probes[1].update(ready='0',failed='1',segment=0,slot=0)
        self.assertFalse(self.verdict()['verified'])
    def test_leaky_gate(self):
        self.probes[0].update(ready='1',failed='0',segment=42,slot=7)
        self.probes.insert(1,dict(self.probes[0],segment=19))
        self.assertFalse(self.verdict()['verified'])
    def test_loan_in_parallel_route(self):
        self.probes[2]['slot']=7
        self.assertFalse(self.verdict()['verified'])
    def test_initial_offset_and_lane_end(self):
        self.probes.insert(1,self.probes[1].copy())
        self.assertTrue(self.verdict()['verified'])
    def test_do_not_collapse_reentry(self):
        self.probes.insert(3,self.probes[1].copy())
        self.assertFalse(self.verdict()['verified'])
    def test_do_not_collapse_changed_slots(self):
        self.probes.insert(2,dict(self.probes[1],slot=3))
        self.assertFalse(self.verdict()['verified'])
    def test_no_return(self):
        self.assertFalse(self.verdict(False)['verified'])
    def test_missing_tick(self):
        del self.frames[1]
        with self.assertRaises(ValueError):self.verdict()
    def test_counts(self):
        self.checks[832]['reservations']=2
        with self.assertRaises(ValueError):self.verdict()
    def test_neighbour_scope(self):
        self.frames[1]['slot']=6
        with self.assertRaises(ValueError):self.verdict()
