from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'plan'))
from followup import WIDTH,intervals

class PersistenceScreen(unittest.TestCase):
    def test_ends(self):
        rows=[dict(end=WIDTH*(i+1),receiver=int(i!=2),margin=1 if i!=4 else .99) for i in range(7)]
        self.assertEqual(intervals(rows),[(0,2*WIDTH),(3*WIDTH,4*WIDTH),(5*WIDTH,7*WIDTH)])
        self.assertEqual(intervals(rows[:2]),[(0,2*WIDTH)])
        self.assertEqual(intervals([]),[])
        with self.assertRaises(ValueError):intervals(rows[:1]+rows[2:4])
