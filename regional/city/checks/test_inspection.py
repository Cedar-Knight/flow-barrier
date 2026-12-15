"""Regression tests for the separately marked rejection film."""
from test_guard import Temp
from film import inspection as demo
import numpy as np

class Inspection(Temp):
    def setUp(self):
        super().setUp()
        self.clock=[dict(time=x+.5) for x in range(0,2000,2)]
        self.hits=[dict(begin=500,end=519,samples=20,advancing=0),dict(begin=800,end=807,samples=8,advancing=0)]
        self.base=[(250,265,'start'),(270,293,'close')]
    def run_cut(self):
        return demo.segments(self.clock,self.base,24,self.hits)
    def test_all_overlaps_once(self):
        parts,source,red=self.run_cut()
        self.assertEqual(red,set(range(250,260))|set(range(400,404)))
        self.assertEqual(source,list(range(226,293))+list(range(376,428)))
        self.assertEqual(demo.runs(i for i,n in enumerate(source) if n in red),[[24,34],[91,95]])
        self.assertEqual(len(parts),2)
    def test_skip_unrecorded_rejected(self):
        self.hits[0]['end']=518
        with self.assertRaises(ValueError):self.run_cut()
    def test_unsafe_stroke_rejected(self):
        self.hits[1]['advancing']=1
        with self.assertRaises(ValueError):self.run_cut()
    def test_clock_regression_rejected(self):
        self.clock[76]['time']=self.clock[75]['time']
        with self.assertRaises(ValueError):self.run_cut()
    def test_missing_frame_rejected(self):
        self.hits.append(dict(begin=567,end=567,samples=1,advancing=0))
        with self.assertRaises(ValueError):self.run_cut()
    def test_missing_caution_rejected(self):
        frame=np.zeros((900,1600,3),dtype=np.uint8)
        with self.assertRaises(ValueError):demo.check_frame(frame,frame,False)
    def test_failed_or_no_rail_required(self):
        with self.assertRaises(ValueError):demo.eligible(dict(mechanism_verified=True),{})
        with self.assertRaises(ValueError):demo.eligible(dict(mechanism_verified=False),dict(partial=True))
