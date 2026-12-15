from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'optics'))
import depth_match as audit
from examples import validate

class DepthTests(unittest.TestCase):
    def test_occupancy_is_one_to_one(self):
        boxes=[[0,0,10,10],[0,0,10,10]]
        self.assertEqual(len(audit.pair(boxes,boxes[:1])),1)
        self.assertEqual(len(audit.pair(boxes[:1],[[0,0,5,10]])),1)
        self.assertEqual(audit.pair(boxes[:1],[[0,0,4,10]]),{})
        with self.assertRaises(ValueError):audit.pair([[2,2,1,3]],boxes)
    def test_best_overlap_cannot_erase_two_hits(self):
        a=[[1,0,11,10],[-2,0,8,10]]
        b=[[0,0,10,10],[4,0,14,10]]
        self.assertEqual([v[0] for v in audit.pair(a,b).values()],[1,0])
    def test_parked_and_hidden(self):
        car=dict(slot=1,role=0,track=3,x=-5,y=0,z=22,fz=-1,keep=1,clipped=0,
                 occluded=0,pixels=100,visibility=.9,reason='visible',x0=1,y0=1,x1=11,y1=11)
        parked=dict(car,slot=2,role=2,x0=14,x1=24)
        hidden=dict(car,slot=3,pixels=0,keep=0,occluded=1,reason='hidden')
        obs=dict(box=[1,1,11,11],sign=-1,stopped=1,weak=1)
        truth,outputs=audit.match([car,parked,hidden],[obs,dict(obs,box=[14,1,24,11])],{1:89})
        self.assertEqual([v['reason'] for v in outputs],['road','parked'])
        self.assertEqual([v['found'] for v in truth],[1,0])
        self.assertEqual([v['group'] for v in truth],['clear','hidden'])
        self.assertEqual([v['brightness'] for v in truth],['dark','unscored'])
        truth,outputs=audit.match([car],[dict(obs,sign=1)],{1:90})
        self.assertEqual((truth[0]['found'],truth[0]['wrong'],truth[0]['brightness']),(0,1,'light'))
        self.assertEqual(outputs[0]['reason'],'direction')
    def test_bytes_match_only_correct_clock(self):
        raw=np.arange(640*360*3,dtype=np.int64).astype('u1')
        entry=dict(accepted='1',mean=raw[::113].mean(),sd=raw[::113].std())
        self.assertEqual(validate(raw.tobytes(),entry).shape,(360,640,3))
        with self.assertRaises(ValueError):validate(raw.tobytes(),dict(entry,accepted='0'))
        with self.assertRaises(ValueError):validate(raw.tobytes(),dict(entry,mean=0))
