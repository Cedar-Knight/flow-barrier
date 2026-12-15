"""The gate clock must not manufacture completions or span lifetimes."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
from times import Point,passages,actual_tick
from dataclasses import replace

class SurveyClock(unittest.TestCase):
    def setUp(self):
        self.car=[Point(i*8,7,19,1 if i<5 else 2,i*10,4.5,False) for i in range(11)]
    def record(self,sign=1,chain=(1,2)):
        return list(passages(self.car,chain,100,24,80,sign))
    def test_interpolation(self):
        row,=self.record()
        self.assertEqual((row['entry_tick'],row['exit_tick'],row['duration']),(19.2,60.8,41.6))
        self.assertEqual(self.record(-1),[])
        self.assertEqual(row['segments'],'1 2')
    def test_opposite(self):
        self.car=[replace(r,station=100-r.station,segment=3-r.segment) for r in self.car]
        row,=self.record(-1)
        self.assertEqual((row['status'],row['direction'],row['segments']),('passed','opposite','2 1'))
    def test_reset_after_gap(self):
        del self.car[5]
        row,=self.record()
        self.assertEqual(row['status'],'gap')
        self.assertIsNone(row['duration'])
    def test_no_early_arrival(self):
        self.car=self.car[:7]
        row,=self.record()
        self.assertEqual(row['status'],'track_end')
        self.assertIsNone(row['exit_tick'])
        row,=passages(self.car,(1,2),100,24,48,1)
        self.assertEqual(row['status'],'horizon')
    def test_wrong_lane_outside_strip(self):
        self.car[4]=replace(self.car[4],lateral=-12.1)
        row,=self.record()
        self.assertEqual(row['status'],'left_road')
    def test_turn(self):
        self.car[6]=replace(self.car[6],station=48)
        self.assertEqual(self.record()[0]['status'],'reversal')
    def test_missing_segment(self):
        self.assertEqual(self.record(chain=(1,3,2))[0]['status'],'incomplete_chain')
    def test_recycled_slot(self):
        self.car[4]=replace(self.car[4],identity=12)
        with self.assertRaises(ValueError):self.record()
    def test_endpoint_on_line(self):
        self.assertEqual(actual_tick(10,18,22,24,24),18)
        with self.assertRaises(ValueError):actual_tick(18,26,24,26,24)
    def test_missing_bracket(self):
        with self.assertRaises(ValueError):actual_tick(10,26,10,30,24)
