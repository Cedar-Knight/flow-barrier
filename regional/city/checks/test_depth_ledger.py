"""Synthetic cases for the offline check. These do not enter the study."""
import unittest
from depth_ledger import align,cardinality,overlap,road_samples

def actor():
    return dict(slot='1',role='0',track='12',x='5',y='0',z='20',fz='1',keep='1',reason='visible',
                clipped='0',occluded='0',visibility='0.8',x0=0,x1=10,y0=0,y1=10)
def box():
    return dict(slot='1',item='0',side='1',reason='road',iou='.5',x0=0,x1=5,y0=0,y1=10)

class LabelLedger(unittest.TestCase):
    def test_maximum_assignment(self):
        self.assertEqual(cardinality([[1,2],[1]]),2)
        self.assertEqual(cardinality([[1],[1]]),1)
        self.assertEqual(cardinality([[],[1],[]]),1)
        self.assertEqual(cardinality([]),0)

    def test_threshold_and_wrong_group(self):
        self.assertEqual(overlap(actor(),box()),.5)
        self.assertEqual(align([actor()],[box()]),{1:'road'})
        for b in (dict(box(),side='-1'),dict(box(),x1=4.999),dict(box(),iou='.7000'),
                  dict(box(),slot='',reason='unmatched',iou='')):
            with self.assertRaises(ValueError):align([actor()],[b])
        with self.assertRaises(ValueError):align([actor()],[box(),dict(box(),item='1')])

    def test_invisible(self):
        a=dict(actor(),keep='0',pixels='0',reason='hidden',visibility='0')
        r=dict(a,group='hidden',found='0',wrong='0',luma='',sign='1',brightness='unscored')
        road_samples([a],[r],{})
        with self.assertRaises(ValueError):road_samples([a],[dict(r,found='1')],{})
        with self.assertRaises(ValueError):align([a],[box()])

    def test_background_boundary(self):
        r=dict(actor(),group='clear',sign='1',found='1',wrong='0',brightness='light',luma='90')
        road_samples([actor()],[r],{1:'road'})
        with self.assertRaises(ValueError):road_samples([actor()],[dict(r,brightness='dark')],{1:'road'})
