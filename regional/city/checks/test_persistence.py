from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"plan"))
from persistence import longest,tally

class Growth(unittest.TestCase):
    def test_repeated_windows_only(self):
        self.assertEqual(longest([0,1,1,0,1,1,1,0]),3*256)
        self.assertEqual(longest([]),0)
    def test_downstream_missing_and_exact_boundary(self):
        cars=np.array([[40,65,64,64],[32,64,63,32]])
        opposite=np.array([[20,30,20,5],[0,0,0,1]])
        onward=np.array([[7,20,20,20],[0,7,8,0]])
        summary,records=tally(cars,opposite,onward)
        self.assertEqual(summary['positive'],1024)
        self.assertEqual(summary['one'],768)
        self.assertEqual(summary['two'],256)
        self.assertEqual(summary['one_with_receiver'],256)
        self.assertEqual([r['receiver'] for r in records],[None,1,0,1])
