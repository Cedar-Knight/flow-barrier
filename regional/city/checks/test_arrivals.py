import sys
import unittest
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/n) for n in ('road','')]
from arrivals import verify

class ArrivalReview(unittest.TestCase):
    @staticmethod
    def trace(trials=3):
        r=[]
        tests=0
        for t,state in [(32,0),(64,1),(160,0)]:
            for source,dest in [(0,4),(1,5),(4,0),(5,1)]:
                deny=source==1 and state!=0
                tests+=deny
                r.append(dict(tick=t,state=state,segment=177,**{'from':source},
                    ok=int(not deny),to=-1 if deny else dest,lane=0 if deny else dest+10,
                    blocked=trials if t>32 else 0,tests=tests))
        return r,[dict(blocked=trials,tests=tests)],[(64,1),(160,0)],(177,),{(177,4):14,(177,5):15}
    def test_probes_do_not_count_as_native(self):
        self.assertTrue(verify(*self.trace())['verified'])
        self.assertFalse(verify(*self.trace(0))['verified'])
    def test_scope_and_restoration(self):
        for n,k,v in [(5,'to',5),(7,'ok',0),(11,'lane',77),(8,'blocked',0),(3,'tick',62),(1,'lane',100)]:
            seq,*a=self.trace()
            seq[n][k]=v
            with self.assertRaises(ValueError):verify(seq,*a)
        seq,*a=self.trace()
        with self.assertRaises(ValueError):verify(seq[:-1],*a)
