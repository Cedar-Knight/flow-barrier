import unittest
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
from targets import check_samples

class TargetAudit(unittest.TestCase):
    def fixture(self):
        a=np.array([[1,121,0,5,2,1,1,.03],[3,12,0,1,2,1,1,-.2],
                    [8,12,0,2,4,1,1,.2],[8,-31,0,3,1,1,1,-.2]])
        records=[dict(tick=t,id=12,step=0,gap=gap,x=x-200,z=z+100,identity=31,
             arriving='1',parking='0',waiting='0',to_x=1,to_z=2,last_x=3,last_z=4)
             for t,x,z,gap in [(3,1,2,-.2),(8,2,4,.2)]]
        return records,a,(-200,100)
    def test_unambiguous(self):
        stats,hits=check_samples(*self.fixture())
        self.assertEqual(stats['samples'],2)
        self.assertEqual(stats['arriving_ticks'],1)
        self.assertEqual(stats['parking_ticks'],0)
        self.assertEqual(len(hits),1)
    def test_reject_missing_or_bad_readouts(self):
        for k,value in (('tick',4),('x',1),('gap',-.1),('parking','2'),('to_z',float('nan'))):
            records,*a=self.fixture()
            records[0][k]=value
            with self.assertRaises(ValueError):check_samples(records,*a)
        with self.assertRaises(ValueError):check_samples([], *self.fixture()[1:])
