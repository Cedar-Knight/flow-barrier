"""An assignment change on the wrong side must not affect the loan ledger."""
from test_guard import Temp
import numpy as np
from transfers import detect

def track(a=6,b=4,t=16,other=1,x=-7000):
    return np.array([(8,1,35778,a,x),(t,other,5620,b,x)],
                    dtype=[(k,'i4') for k in ['t','identity','segment','slot','x10']])
class Transfers(Temp):
    def test_west(self):
        self.assertEqual(len(list(detect(track(),0,16,6))),1)
        self.assertEqual(len(list(detect(track(),0,16,7))),0)
    def test_east(self):
        self.assertEqual(len(list(detect(track(5,7),0,16,7))),1)
        self.assertEqual(len(list(detect(track(5,7),0,16,6))),0)
    def test_close_and_gap(self):
        self.assertEqual(list(detect(track(),0,15,6)),[])
        self.assertEqual(list(detect(track(t=24),0,24,6)),[])
        self.assertEqual(list(detect(track(other=2),0,24,6)),[])
        self.assertEqual(list(detect(track(x=-4100),0,24,6)),[])
        self.assertEqual(list(detect(track(3,6),0,24,6)),[])
