"""Regression and mutation checks for the independent SUMO replay clock."""
import unittest
from micro_check import transfers


class MinuteTarget(unittest.TestCase):
    def apply(self,trace,approved):
        transfers(dict(trace=trace,changes=trace.count('=')),approved)

    def test_pending(self):
        self.apply('360>417=3|1380>1451=2|1451>1456.5=3|1500>1529=2',
                   set(range(360,1380,60))|{1440})

    def test_retracted(self):
        self.apply('120>270=3|270>290=2',{120})

    def test_absent(self):
        self.apply('',set())

    def test_out_of_phase(self):
        for t in (119.5,120.5,135,180):
            with self.assertRaises(ValueError):
                self.apply(f'{t}>206=3|206>283=2',{120})

    def test_wrong_return(self):
        with self.assertRaises(ValueError):
            self.apply('120>130=3|180>192=2',{120,180,240})

    def test_missing_and_unapproved(self):
        with self.assertRaises(ValueError):self.apply('',{300})
        with self.assertRaises(ValueError):self.apply('120>132=3|180>192=2',set())

    def test_stale_after_a_pending_transfer(self):
        with self.assertRaises(ValueError):
            self.apply('120>132=3|180>320=2|320>336=3|360>372=2',{120,240})

    def test_horizon(self):
        self.apply('1500>1567.5=3|1567.5>1602=2',{1500})


if __name__=='__main__':unittest.main()
