import sys
import unittest
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/n) for n in ('road','')]
from arrivals import verify,departure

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
    @staticmethod
    def both(count=2):
        a=ArrivalReview.trace()
        a[0][7].update(ok=0,to=-1,lane=0)
        d=[dict(r,tests=int(idx>0),blocked=count if idx>0 else 0) for idx,r in enumerate(a[0][3::4])]
        return a,d,[dict(blocked=count,tests=1)]

    def test_departure_is_optional_and_counts_only_native_calls(self):
        for c in (0,3):
            a,d,s=self.both(c)
            self.assertTrue(verify(*a,True)['verified'])
            with self.assertRaises(ValueError):verify(*a)
            self.assertEqual(departure(a[0],d,s)['verified'],bool(c))
        with self.assertRaises(ValueError):verify(*self.trace(),True)

    def test_departure_tampering(self):
        for i,k,v in [(0,'blocked',1),(1,'segment',24),(1,'ok',1),(1,'tick',119),
                      (2,'blocked',0),(1,'tests',0),(2,'lane',0)]:
            a,d,s=self.both()
            d[i][k]=v
            with self.assertRaises(ValueError):departure(a[0],d,s)
        a,d,s=self.both()
        with self.assertRaises(ValueError):departure(a[0],d[1:],s)
        s[0]['blocked']+=1
        with self.assertRaises(ValueError):departure(a[0],d,s)

    def test_scope_and_restoration(self):
        for n,k,v in [(5,'to',5),(7,'ok',0),(11,'lane',77),(8,'blocked',0),(3,'tick',62),(1,'lane',100)]:
            seq,*a=self.trace()
            seq[n][k]=v
            with self.assertRaises(ValueError):verify(seq,*a)
        seq,*a=self.trace()
        with self.assertRaises(ValueError):verify(seq[:-1],*a)
