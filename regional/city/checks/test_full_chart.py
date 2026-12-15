"""Reject an incorrect tab on a fully decoded frame."""
import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'view'))
from encode import select_frame

class RecordedPanel(unittest.TestCase):
    def test_active_tab(self):
        for side,(a,b) in enumerate(((42,115),(128,212),(223,291))):
            frame=np.zeros((900,1600,3),np.uint8)
            frame[147:171,a:b,0]=160
            self.assertEqual(select_frame(frame,side),160)
            with self.assertRaises(ValueError):select_frame(frame,(side+1)%3)
    def test_unreadable(self):
        for x in (np.full((900,1600,3),100,np.uint8),np.zeros((640,360,3),np.uint8)):
            with self.assertRaises(ValueError):select_frame(x,0)
