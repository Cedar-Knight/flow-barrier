import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
import clocks

class ExchangeTimes(unittest.TestCase):
    def make(self):
        return [dict(action=name,tick=n) for name,n in zip(clocks.KEYS,[10,14,20,40,50,60])]
    def test_occupancy_and_booking(self):
        r=clocks.split(self.make(),70,True)
        self.assertEqual([r[k] for k in ('scheduled_wait','start_to_open','total_closed','accepting','observed_open','drain','cycle')],
                         [4,10,16,20,30,10,46])
        self.assertIsNone(clocks.split(self.make(),70,False)['accepting'])
    def test_no_invented_tail(self):
        for i in (1,2,3,4,5):
            q=clocks.split(self.make()[:i],70,False)
            self.assertEqual(q['censored'],1)
            self.assertIsNone(q['total_closed'])
        for i in (1,2,3,4):
            v=self.make()
            v.pop(i)
            with self.assertRaises(ValueError):clocks.split(v,70,True)
        with self.assertRaises(ValueError):clocks.split(self.make(),59,True)
