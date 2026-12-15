import unittest
import sys
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/k) for k in ('road','.')]
from inside import SEG,MID,wanted,channel,parking

class Channel(unittest.TestCase):
    def setUp(self):
        self.lanes=[dict(segment=j,slot=k,id=i*10+k) for i,j in enumerate(SEG) for k in range(4,8)]
        self.gates=[dict(tick=t,event=name,owned=n,connections=n,mismatched=0,uturn_changed=0)
                    for t,name,n in [(0,'BASE',0),(128,'ON',18),(160,'SAMPLE',18),(192,'SAMPLE',18),(192,'OFF',0)]]
        self.edges=wanted(self.lanes)
        self.source={(9519,15,17)}
        self.curbs=[dict(tick=t,state=s,blocked=int(s!=0),offers=q,declined=d,
            existing=1,present=8+a-r,added=a,removed=r) for t,s,q,d,a,r in [
            (1,0,0,0,0,0),(32,0,1,0,1,0),(64,1,1,0,1,0),(96,3,3,2,1,1),
            (128,2,4,3,1,1),(160,0,6,3,2,1)]]
        self.states={32:0,64:1,96:3,128:2,160:0}

    def review(self):
        return channel(self.gates,[self.source,self.edges,self.source],self.lanes,128,192)

    def test_west(self):
        desired=wanted(self.lanes,True)
        self.assertEqual(len(desired),18)
        self.assertIn((9519,16,6),desired)
        self.assertIn((9519,4,14),desired)
        self.assertNotIn((9519,6,16),desired)
        for i in (5,7):
            for j in (5,7):self.assertIn((9519,10+i,j),desired)
        result=channel(self.gates,[self.source,desired,self.source],self.lanes,128,192,west=True)
        self.assertTrue(result['verified'])
        self.assertFalse(channel(self.gates,[self.source,self.edges,self.source],self.lanes,128,192,west=True)['verified'])

    def test_connectors(self):
        self.assertEqual(len(self.edges),18)
        self.assertIn((9519,15,5),self.edges)
        self.assertIn((7715,17,27),self.edges)
        self.assertIn((10595,26,34),self.edges)
        self.assertTrue(self.review()['verified'])
        self.edges.add((9519,15,17))
        self.assertFalse(self.review()['verified'])
    def test_missing(self):
        self.edges.remove((9519,7,17))
        self.assertFalse(self.review()['verified'])
    def test_interval(self):
        for field,bad in (('owned',0),('connections',16),('uturn_changed',1),('mismatched',1),('tick',161)):
            prev=self.gates[2][field];self.gates[2][field]=bad
            with self.assertRaises(ValueError):self.review()
            self.gates[2][field]=prev
    def test_parking(self):
        result=parking(self.curbs,self.states,32,128)
        self.assertEqual((result['declined'],result['stock_at_restoration'],result['removed_while_closed']),(3,8,1))
        for i,k,v in [(5,'declined',4),(2,'blocked',0),(3,'offers',2),(4,'present',9),(1,'offers',-1)]:
            x=[dict(r) for r in self.curbs]
            x[i][k]=v
            with self.assertRaises(ValueError):parking(x,self.states,32,128)
