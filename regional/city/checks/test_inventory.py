import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'optics'))
from instant import supplement
from slow_labels import identify

class Inventory(unittest.TestCase):
    def test_supplement_without_speed(self):
        def item(key,x=4.5,z=30.,q=.7,w=2.,park=0.,trailer=0.):
            return key,(x,z,w,q,park,trailer,.6,1 if x>0 else -1)
        probes=[item(0,x=-4.5),item(1),item(2,z=41),item(3,q=.8),
                item(4,x=7.5,park=.87),item(5,x=7.5,trailer=.77),item(6,x=7.5,q=.53),
                item(7,x=-7.5,z=21.),item(8,x=7.5,w=.2),item(9,x=9.1)]
        self.assertEqual(supplement(probes,{0},[(-7,20)],14.,40.,9.,.55,0.),[(3,1)])
        self.assertEqual(supplement([item(1,x=-5.)],set(),[],14.,40.,9.,.55,0.),[(1,-1)])

    def test_pairs_stay_local(self):
        def body(t,z,site=0,found=1):
            return dict(site=str(site),frame=str(t),slot='2',tick=str(t*60),track='20',
                        z=str(z),sign='1',model='2',found=found)
        def estimate(r,stopped):
            return dict(r,reason='road',stopped=stopped)
        a,b,c,d,e=body(0,18),body(1,19),body(2,26),body(3,26,found=0),body(4,26,1)
        data=identify([a,b,c,d,e],[estimate(a,0),estimate(b,1),estimate(c,1),estimate(e,1)])
        self.assertEqual([data[k] for k in ('paired','slow','caught','false','miss','unconfirmed')],[3,2,1,1,1,1])
        with self.assertRaises(ValueError):identify([a,b],[estimate(a,0),estimate(a,1)])
        with self.assertRaises(ValueError):identify([a,b],[estimate(a,0)])
