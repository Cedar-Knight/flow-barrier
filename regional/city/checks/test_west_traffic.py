from test_guard import Temp
from west_traffic import edges
import numpy as np

def pair(id2=24,end=624,source=3,target=6):
    return np.array([(24,616,20472,source),(id2,end,2739,target)],
                    dtype=[(k,'i4') for k in ('identity','t','segment','slot')])

class Approach(Temp):
    def test_assignment_witness(self):
        for arm in (3,5):
            a,b=edges(pair(source=arm),616,624)[0]
            self.assertEqual((a['slot'],b['slot']),(arm,6))
        self.assertEqual(len(edges(pair(source=3,target=7),616,624)),1)
    def test_outside_period(self):
        self.assertEqual(edges(pair(),624,664),[])
        self.assertEqual(edges(pair(),592,623),[])
    def test_gap_reuse_arm(self):
        for a in (pair(id2=29),pair(end=632),pair(source=4)):
            self.assertEqual(edges(a,600,680),[])
