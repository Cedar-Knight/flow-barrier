import math
import unittest

from fixture_ledger import nearest,series


class HorizontalScreen(unittest.TestCase):
    def test_end_caps(self):
        a,b=(0.,300.,0.),(2.,300.,0.)
        self.assertAlmostEqual(nearest(2.2,0,a,b),.2)
        self.assertAlmostEqual(nearest(-.1,.1,a,b),math.sqrt(.02))
        self.assertAlmostEqual(nearest(1,.1,a,b),.1)

    def test_slanted_link(self):
        a,b=(5.5,1.,1.),(7.5,90.,3.)
        self.assertAlmostEqual(nearest(6.5,2.,a,b),0)
        self.assertAlmostEqual(nearest(7.,2.,b,a),math.sqrt(.125))

    def test_motion_only(self):
        sample=[[(0,3,z),(2,3,z),(4,3,z)] for z in (-1,0,1)]
        self.assertEqual(series(sample,dict(x=1,z=0)),[1.,0.,1.])
