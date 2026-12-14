"""Synthetic invariants for the causal count model. These are not study data."""
import inspect
import random
import unittest

import stock
from stock import CORRECTION, Local, Sample, Segment, WINDOW
from stock_trial import run


def frame(t,positive=0,negative=0,a=0.,b=0.,ok=True):
    return Sample(float(t),(positive,negative),(a,b),ok)


class Checks(unittest.TestCase):
    def test_irregular_shared_exposures(self):
        gen=random.Random(1704)
        station=Local()
        t=0.
        history=[]
        for _ in range(800):
            t+=gen.choice([.5,1.,2.,12.,32.,112.,128.,262.])
            history.append((t,gen.randrange(2),gen.randrange(2)))
            totals=tuple(sum(v[j] for v in history if t-WINDOW<v[0]<=t) for j in (1,2))
            station.push(frame(t,*totals))
            self.assertEqual(station.count(t),tuple(sum(v[j] for v in history) for j in (1,2)))
            self.assertEqual(station.count(t-90),tuple(sum(v[j] for v in history if v[0]<=t-90)
                                                     for j in (1,2)))

    def test_out_of_order_and_decreasing(self):
        station=Local()
        station.push(frame(30,1))
        for bad in [frame(27),frame(30),frame(31),frame(35,-1),frame(60,a=float('nan'))]:
            with self.assertRaises(ValueError):station.push(bad)

    def test_direction_and_residuals(self):
        segment=Segment(2)
        _,valid,both=segment.poll(128,[[frame(105,2,1,1,.5)],[frame(105,3,5,1.5,1)]])
        self.assertEqual(valid,'good')
        self.assertEqual((both[0]['signed'],both[1]['signed']),(-1,4))
        self.assertEqual((both[0]['inlet'],both[1]['inlet']),(2,5))
        self.assertEqual((both[0]['balance'],both[0]['correct_ends']),(0,0))
        self.assertAlmostEqual(both[1]['correct_ends'],4+CORRECTION*(.75*72/26-4))
        self.assertNotIn('centre',both[0])

    def test_absent_stale_and_partial(self):
        segment=Segment(2)
        for t,left,right,expected in [(128,[frame(124)],None,'missing'),
                (256,[frame(200)],[frame(200)],'stale'),
                (384,[frame(378)],[frame(380)],'unaligned')]:
            self.assertEqual(segment.poll(t,[left,right]),(None,expected,None))
            self.assertEqual(segment.filters[0].prior,{})
        self.assertEqual(segment.poll(512,[[frame(484,ok=False)],[frame(484)]])[1],'partial')
        with self.assertRaises(ValueError):segment.poll(640,[[frame(641)],[frame(641)]])

    def test_clock_cannot_use_later_messages(self):
        x=[frame(110,1),frame(120,3),frame(245,3),frame(250,8)]
        y=[frame(110),frame(120,1),frame(245,1),frame(250,2)]
        polls=[(128,[120,110]),(256,[245,250])]
        records=list(run([x,y],polls))
        self.assertEqual([r['shutter'] for r in records],[110,110,245,245])
        self.assertEqual(records[0]['incoming'],1)
        self.assertEqual(records[2]['incoming'],4)
        self.assertEqual(records[2]['outgoing'],1)
        self.assertEqual(records[2]['inlet'],1)
        self.assertEqual(records,list(run([x[:-1],y],polls)))

    def test_middle_and_spacing(self):
        feeds=[[frame(124,a=v)] for v in (1,5,2,3,4)]
        x=Segment(5).poll(128,feeds)[2][0]
        for field in ('centre','three','five','ends'):
            self.assertAlmostEqual(x[field],3*72/26)
        self.assertEqual(set(stock.Sample.__annotations__),{'time','pairs','stock','quality'})
        self.assertNotIn('open(',inspect.getsource(stock))


if __name__=='__main__':unittest.main()
