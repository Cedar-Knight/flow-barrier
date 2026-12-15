"""Clock, accounting and blinded site ranking tests. No game process."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'optics'))
from sparse import compare,pick,decisions,mean_vote,ALL

def sample(t=100,k=0,at=None,i=0,**values):
    d=dict(site=i,frame=k,t=t,complete_tick=t if at is None else at,
           valid=104,gap=21,model_ms=1,pairs_f=2,stock_f=1,stopped_f=1,
           pairs_b=0,stock_b=0,stopped_b=0)
    d.update(values)
    return d

class Evidence(unittest.TestCase):
    def test_delayed(self):
        values=dict(decisions([sample(at=101),sample(122,1,at=129,gap=22)],(0,1),(100,101,128,129)))
        self.assertEqual(values[100],{0:None,1:None})
        self.assertEqual(values[101][0],(6.5,0))
        self.assertEqual(values[128],values[101])
        self.assertEqual(values[129],values[100])

    def test_future(self):
        results=dict(decisions([sample(101,at=99)],(0,),(100,101,129,130)))
        self.assertEqual([v[0] is not None for v in results.values()],[False,True,True,False])

    def test_no_cherry_picking(self):
        values=dict(decisions([sample(),sample(102,1,model_ms=-1)],(0,),(104,)))
        self.assertIsNone(values[104][0])
        self.assertIsNone(mean_vote([(10,0),None]))
        self.assertEqual(mean_vote([(10,0),(0,10)]),0)
        self.assertEqual(mean_vote([(10,0),(1,0)]),1)
        self.assertEqual(mean_vote([(0,2),(0,3)]),0)

    def test_no_invisible_slots_or_truth(self):
        for noise in (-1,0,1):
            values=dict(decisions([sample(ref_vote=noise),dict(site=1,t=-2)],(0,),(102,)))
            self.assertEqual(values[102],{0:(6.5,0)})

    def test_invalid(self):
        for x in ([sample(k=1)],[sample(),sample()],[sample(stock_f=float('nan'))],
                  [sample(stopped_b=-.2)],[sample(pairs_b=-2)],[sample(at=105),sample(101,1,at=104)]):
            with self.assertRaises(ValueError):list(decisions(x,(0,),(128,)))
        with self.assertRaises(ValueError):list(decisions([],(),(128,128)))
        with self.assertRaises(ValueError):mean_vote([])

    def test_three_class(self):
        r=compare([1,1,-1,-1,-1,0,0,0],[1,None,-1,1,0,1,None,0])
        self.assertEqual((r['correct_active'],r['neutral_miss'],r['missing'],r['reverse'],r['false_action']),(2,1,2,1,1))
        self.assertEqual((r['agreement'],r['exact'],r['balanced_pct']),(3,'7/18',38.8889))
        self.assertEqual(compare([0,0],[None,0])['exact'],'1/2')

    def test_tie_breaks(self):
        equal={s:compare([1,0],[-1,0]) for s in ALL}
        self.assertEqual(len(equal),31)
        self.assertEqual(pick(equal)['0'],[0])
        equal[2,4]=compare([1,0],[1,1])
        self.assertEqual(pick(equal)['0'],[2,4])
        equal[1,3,4]=compare([1,0],[0,0])
        self.assertEqual(pick(equal)['0'],[1,3,4])
        equal[3,4]=compare([1,0],[1,0])
        self.assertEqual(pick(equal)['0'],[3,4])
        self.assertEqual(pick(equal)['5'],[0,1,2,3,4])
