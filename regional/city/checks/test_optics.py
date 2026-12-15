"""Test only the offline clock and decision audit. No engine or model fixtures."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'optics'))
from metrics import check_poll
from score import summary

class Poll(unittest.TestCase):
    def request(self,at=100,now=128,valid=104,gap=21,model=1,ok=True,done=None,change=None):
        values={'valid':str(valid),'span':'128','gap':str(gap)}
        poll=dict(**values,age=str(now-at),tick=str(now),sample_t=str(at),usable=str(int(ok)))
        found=dict(**values,t=str(at),model_ms=str(model),complete_tick=str(now if done is None else done))
        if change:poll.update(change)
        return check_poll(poll,found)[0]

    def test_limits(self):
        self.assertTrue(self.request())
        for data in ({'at':99.99},{'at':128.1},{'valid':103.99},{'gap':21.01},{'model':-1}):
            with self.subTest(data=data):
                self.assertFalse(self.request(ok=False,**data))
                with self.assertRaises(ValueError):self.request(**data)

    def test_latency(self):
        with self.assertRaisesRegex(ValueError,'before worker'):self.request(done=129)
        for data in ({'sample_t':99},{'age':0},{'valid':'121'},{'gap':'19'},{'span':'1'}):
            with self.subTest(data=data),self.assertRaises(ValueError):self.request(change=data)

    @staticmethod
    def rows(pairs):
        return [dict(run='fixture',block=1,budget=1,side=side,usable=int(b is not None),
                     ref_vote=a,rgb_vote=b,truth_pairs=1,rgb_pairs=1,
                     truth_stock=1,rgb_stock=1,truth_stopped=0,rgb_slow=0)
            for a,b in pairs for side in ['f','b']]

    def test_no_reading(self):
        record,=summary(self.rows([(1,None),(0,None)]))
        self.assertEqual((record['active_all'],record['unavailable_active'],record['valid'],record['no_reading']),(1,1,0,2))
        self.assertIsNone(record['counts_mae'])

    def test_active_partition(self):
        rec,=summary(self.rows([(1,1),(1,None),(-1,1),(1,0),(0,1),(0,0)]))
        self.assertEqual([rec[k] for k in ('windows','valid','active_all','active','correct_active','unavailable_active',
            'reverse_calls','neutral_misses','false_actions','agreement')],[6,5,4,3,1,1,1,1,1,2])

    def test_disallow_zero_fill(self):
        data=self.rows([(1,None)])
        for x in data:x['rgb_vote']=0
        with self.assertRaisesRegex(ValueError,'Missing prediction'):list(summary(data))
