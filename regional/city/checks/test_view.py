"""Check native paired changes, missing masks and camera alignment."""
from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from view.review import changes,paired

class Changes(unittest.TestCase):
    def setUp(self):
        self.maps=np.array([[[1000,2,1,0,2,0,-1,-1]],[[0,1,2,1000,2,-1,0,-1]]],dtype='<i2')
        self.expected=np.array([[-1000,-1,1,1000,0,-32768,-32768,-32768]],dtype='<i2')

    def test_missing_not_fewer(self):
        np.testing.assert_array_equal(changes(self.maps,self.expected),[[1,1,1,1,1,0,0,0]])

    def test_sign(self):
        with self.assertRaises(ValueError):changes(self.maps[::-1],self.expected)
        for i in range(self.expected.shape[1]):
            data=self.expected.copy()
            data[0,i]=0 if i!=4 else -1
            with self.assertRaises(ValueError):changes(self.maps,data)

    def test_camera(self):
        a=dict(run='0',tick='100',zoom='1',source_frame='150',x=1,y=2,z=0,fx=0,fy=0,fz=1)
        b=dict(a,run='2')
        self.assertEqual(paired(a,b,2),(0,0))
        for k in ('tick','zoom','source_frame','run'):
            with self.assertRaises(ValueError):paired(a,dict(b,**{k:'3'}),2)
        self.assertAlmostEqual(paired(a,dict(b,x=1.2),2)[0],.2)
