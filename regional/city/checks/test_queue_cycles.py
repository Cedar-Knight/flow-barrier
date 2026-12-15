from test_guard import Temp
from queue_cycles import green_windows,at_release,positions
import numpy as np

class Release(Temp):
    def test_only_complete_phase(self):
        series={t:int((t-256)%1504 in range(928,1248)) for t in range(256,2800,8)}
        self.assertEqual(green_windows(series,2792),[(1184,1504)])
        series.pop(304)
        with self.assertRaises(ValueError):green_windows(series,2792)
    def test_no_identity_credit_after_gap(self):
        result=at_release({10:{1,2},18:{1},26:{2,3}},10,26)
        self.assertEqual([result[k] for k in ('before','end','also_at_end','held_throughout','new_at_end')],[2,2,1,0,1])
    def test_track_across_different_assignment_without_credit_for_gap(self):
        records=[(0,1,5,130,5),(0,2,0,130,5),(0,3,7,130,5),(0,4,7,130,5),
                 (8,1,5,35,2),(8,2,50,5,2),(8,4,8,-1,1),(16,1,0,40,2),(16,2,60,25,8),
                 (16,3,70,-3,2),(16,4,6,-100,8)]
        data=np.array(records,dtype=[(k,'i4') for k in ['t','identity','v100','x10','z10']])
        outputs=positions(data,0,16,{1,2,3,4},np.zeros(2),np.array([1.,0.]))
        self.assertEqual([r['outcome'] for r in outputs],['still','moving_inside','unknown','beyond'])
    def test_green_starts_do_not_imply_clearance(self):
        r=at_release({8:{1,2},16:{1},24:{1}},8,24)
        self.assertEqual(r['held_throughout'],1)
        self.assertEqual(r['any_empty'],0)
