import sys
import unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from film import visible

class OpticalTransfer(unittest.TestCase):
    def test_stripe_pairs(self):
        image=np.zeros((90,160,3),np.uint8)
        refs=[]
        for n in range(9):
            x=6+n*16
            image[43:48,x-3:x+3]=[40,137,226]
            image[43:48,x+5:x+11]=[200,220,214]
            refs.append([[(x+.5)/160,.5],[(x+8.5)/160,.5]])
        value=np.array(refs)
        self.assertEqual(visible.optical(image,value)[0],9)
        self.assertEqual(visible.optical(image,value[:,::-1])[0],0)
        self.assertEqual(visible.optical(image*0+140,value)[0],0)
        with self.assertRaises(ValueError):visible.optical(image,value+1)
    def test_viewport(self):
        pts=np.array([[[[.6,.5],[.75,.25]]]]*2)
        box=np.array([[0,.105,1,.895],[.25,.25,.5,.5]])
        values=visible.screen_coordinates(pts,box)
        np.testing.assert_allclose(values[0,0],[[.6,.5525],[.75,.32875]])
        np.testing.assert_allclose(values[1,0],[[.55,.5],[.625,.375]])
        for bad in (box[:1],box*1.1,box*0,box*np.nan):
            with self.assertRaises(ValueError):visible.screen_coordinates(pts,bad)
        with self.assertRaises(ValueError):visible.camera_rect(Path('unknown'),[{}])
        with self.assertRaises(ValueError):visible.camera_rect(Path('unknown'),[{'rect_x':.25}])
        measured,proof=visible.camera_rect(Path('new'),[dict(rect_x='0',rect_y='.105',rect_w='1',rect_h='.895')])
        self.assertEqual(proof['source'],'runtime')
        np.testing.assert_allclose(measured,box[:1])
    def test_frames(self):
        samples=[dict(stroke='MOVE',returning=b) for b in (0,1) for _ in range(60)]
        coverage=[dict(returning=b,matched=3 if k<39 else 2) for b in (0,1) for k in range(60)]
        self.assertEqual(visible.movement_test(samples,coverage)[0]['confirmed_pct'],65)
        with self.assertRaises(ValueError):visible.movement_test(samples,coverage[1:])
        coverage[60]['matched']=1
        with self.assertRaises(ValueError):visible.movement_test(samples,coverage)
    def test_pose(self):
        log=[0]*417+[1,2,3,4]
        f=dict(stroke='MOVE',displayed='CLEAR_WAIT',pose=2.5,action_t=0,time=418.5,newest=420,
               zoom=1,guides=0,focus_x=.5,focus_y=.5,residual=.0004,joint=22,state=1,returning=0)
        self.assertEqual(visible.verify_poses([f],log)['moving_frames'],[1,0])
        for k,v in dict(pose=3.5,stroke='HOLD',guides=1,focus_x=.1,residual=.002,state=3,zoom=.8).items():
            with self.subTest(field=k),self.assertRaises(ValueError):visible.verify_poses([dict(f,**{k:v})],log)
