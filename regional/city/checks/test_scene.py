import sys
import unittest
from pathlib import Path
import numpy as np
import cv2
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/k) for k in ('view','.')]
from scene_review import resemblance

class RehearsalImages(unittest.TestCase):
    def setUp(self):
        self.img=np.zeros((900,1600,3),dtype=np.uint8)
        self.img[220:,45:550]=[250,126,50]
        self.img[450:,550:]=[70,20,220]
    def test_valid_projection(self):
        scaled=cv2.resize(self.img,(1475,830))
        self.assertGreater(resemblance(scaled,self.img)['correlation'],.99)
    def test_channel_order(self):
        with self.assertRaises(ValueError):resemblance(self.img[:,:,::-1],self.img)
    def test_upright(self):
        with self.assertRaises(ValueError):resemblance(self.img[::-1],self.img)
    def test_wrong_time(self):
        with self.assertRaises(ValueError):resemblance(np.roll(self.img,70,axis=1),self.img)
