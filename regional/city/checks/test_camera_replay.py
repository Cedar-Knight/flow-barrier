"""Reject missing sides, stale observations, and a moved demand decision."""
import unittest
from camera_replay import decision,votes

def window(good=True):
    rows=[]
    for side,n in [('f',2),('b',0)]:
        r=dict(site='0',end='384',side=side,segment='35778',budget='5',usable=str(int(good)),
            truth_pairs=str(n),truth_stock='0',truth_stopped='0',ref_vote='1',
            rgb_pairs=str(2-n),rgb_stock='0',rgb_slow='0',rgb_vote='-1')
        if not good:
            for k in ('rgb_pairs','rgb_stock','rgb_slow','rgb_vote'):r[k]=''
        rows.append(r)
    return rows

class CameraReplay(unittest.TestCase):
    def test_decision_boundary(self):
        self.assertEqual(decision((3,1)),1)
        self.assertEqual(decision((1,3)),-1)
        self.assertEqual(decision((10,8)),0)
        self.assertEqual(decision((2,0)),0)

    def test_count_reversal(self):
        _,counts,errors=votes(window())
        self.assertEqual(counts['active_all'],1)
        self.assertEqual(counts['reverse_calls'],1)
        self.assertEqual(errors['counts_mae'],[2,2])

    def test_missing_is_separate(self):
        a=window(False)
        _,counts,_=votes(a)
        self.assertEqual(counts['unavailable_active'],1)
        self.assertEqual(counts['neutral_misses'],0)
        a[0]['rgb_vote']='0'
        with self.assertRaises(ValueError):votes(a)

    def test_inconsistent_pairs(self):
        a=window()
        for data in [a[:1],a+a[:1],[a[0],dict(a[1],segment='3')],[a[0],dict(a[1],usable='0')]]:
            with self.assertRaises(ValueError):votes(data)

    def test_changed_estimate(self):
        a=window()
        a[0]['rgb_pairs']='7'
        with self.assertRaises(ValueError):votes(a)

    def test_impossible_stock(self):
        a=window()
        a[1]['truth_stopped']='0.5'
        with self.assertRaises(ValueError):votes(a)

if __name__=='__main__':unittest.main()
