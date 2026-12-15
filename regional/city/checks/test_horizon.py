import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'optics'))
from horizon import persist,measure

class DurationTest(unittest.TestCase):
    def test_missing_breaks_run(self):
        self.assertEqual(persist([1,None,1,1,0,-1,1,-1,-1],2),[0,None,0,1,0,0,0,0,-1])
    def test_first_call_only_at_end_of_observation(self):
        labels=[1,1,1,0,-1,1]
        summary,records=measure([128*i for i in range(6)],labels,[0,1,1,-1,None,-1],{'case':128},{})
        self.assertEqual([r['polls'] for r in records],[3,1,1])
        self.assertEqual(records[0]['lag'],128)
        self.assertEqual(records[0]['remaining_ticks'],128)
        self.assertEqual((records[0]['left_edge'],records[2]['right_edge']),(1,1))
        self.assertEqual((summary['correct_active'],summary['calls'],summary['precision_pct']),(2,4,50))
        self.assertEqual((summary['covers_case'],summary['detected']),(1,1))
    def test_no_positives(self):
        summary,rows=measure([128,256],[0,0],[0,0],{'case':400},{})
        self.assertEqual(rows,[])
        self.assertIsNone(summary['precision_pct'])
        self.assertIsNone(summary['max_remaining'])
    def test_no_stitched_runs(self):
        with self.assertRaises(ValueError):measure([128,385],[1,1],[1,1],{},{})
