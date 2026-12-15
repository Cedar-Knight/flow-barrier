import sys
import unittest
from pathlib import Path
import numpy as np
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/n) for n in ('view','road','')]
from flows import aggregate
from direction_check import rebuild

class DirectionalTests(unittest.TestCase):
    def test_split_edges(self):
        data=np.array([(8,0),(128,10),(136,9),(256,0)],dtype=[('t','u4'),('v100','u2')])
        groups=np.array([1,1,-1,0])
        self.assertEqual(aggregate(data,groups,256).tolist(),[[2,1,0,0,0,0],[0,0,1,1,1,1]])
        data['t'][3]=0
        with self.assertRaises(ValueError):aggregate(data,groups,256)
    def reference(self):
        raw=[]
        display=[]
        for side in (0,1):
            for i in range(256):
                raw.append(dict(arm=side,hi=128*(i+1),gaining=4,gaining_stop=2,giving=2,giving_stop=2,
                                unknown=1,unknown_stop=0))
                for d,total,slow,rate in ((0,4,2,'50.00%'),(1,2,2,'100.00%')):
                    value=256 if i==255 else 2
                    display.append(dict(arm=side,step=i,side=d,samples=total*value,near=slow*value,
                                        label=rate if total*value>=8 else '—'))
        return raw,display,[[1024,512,512,512,256,0]]*2

    def test_missing_data_is_separate(self):
        result=rebuild(*self.reference())
        self.assertEqual(result['missing'],510)
        self.assertEqual(result['labels'],['50.00%','50.00%','100.00%','100.00%'])
    def test_wrong_direction_counts_fail(self):
        for i,key,value in ((0,'label','48.00%'),(1,'label','0.00%'),(1012,'near',2),(501,'samples',18),
                            (0,'side',1)):
            raw,display,sums=self.reference()
            display[i][key]=value
            with self.assertRaises(ValueError):rebuild(raw,display,sums)
        raw,display,sums=self.reference()
        raw[5]['hi']+=128
        with self.assertRaises(ValueError):rebuild(raw,display,sums)
