import math
import unittest

from fixture_ledger import nearest,series
from band import gauge
from section_ledger import elevation,projection,direct_levels


class HorizontalScreen(unittest.TestCase):
    def test_gauge(self):
        samples=[]
        for n in (512,1024):
            for k in range(-1,24):
                left=round(.4*n) if k==-1 else n//2-n//8
                y=n//4 if k==-1 else n*3//4
                samples.append(dict(resolution=n,ray=k,x0=left,x1=n-1-left,rows=y,pixels=(n-2*left)*y,scale=1))
        self.assertAlmostEqual(gauge(samples)['radius_m'],.259)
        for i,key,v in [(0,'pixels',0),(0,'rows',0),(0,'x1',-1),(0,'scale',.5),
                        (12,'scale',0),(2,'x0',0),(16,'rows',0),(31,'ray',24),(30,'x0',100)]:
            bad=samples.copy()
            bad[i]={**bad[i],key:v}
            with self.assertRaises(ValueError):gauge(bad)
        with self.assertRaises(ValueError):gauge(samples[:-1])

    def test_road_template(self):
        controls=[]
        for n in (512,1024):
            for i in range(-62,63):
                for tag in ('control','template'):
                    y=300*(int(i>20)-int(i< -20)) if tag=='control' else -300*int(abs(i)>22)
                    hits=n*n//8192 if tag!='control' or abs(i)<=60 else 0
                    controls.append(dict(object=tag,resolution=n,column=i,offset_m=i/8,
                        low_mm=y,median_mm=y,high_mm=y,hit=hits))
        r=elevation(controls)
        self.assertEqual([v['rise_mm'] for v in r['template']],[300,300])
        self.assertEqual([v['first_below_half_m'] for v in r['template']],[2.875,2.875])
        with self.assertRaises(ValueError):elevation(controls[:-1])
        controls[42]['low_mm']=-400
        with self.assertRaises(ValueError):elevation(controls)

    def test_independent_road_sample(self):
        data=[]
        for n in range(-62,63):
            level=0 if abs(n)<=20 else -300
            data.append(dict(object='template',column=n,readable=1,points=5,lower_mm=level,upper_mm=level))
        data.extend(dict(object='built',column=k,readable=0,points=0,lower_mm='',upper_mm='') for k in range(-62,63))
        opt={'template':[dict(centre_mm=0,inner_lane_mm=-300)]}
        stats=direct_levels(data,opt)
        self.assertFalse(stats['built']['readable'])
        self.assertEqual(stats['template']['rise_mm'],300)
        opt['template'][0]['centre_mm']=-300
        with self.assertRaises(ValueError):direct_levels(data,opt)
        with self.assertRaises(ValueError):direct_levels(data[1:],{})

    def test_projection(self):
        trials=[dict(variant=test,cut_mm=h,mask=0 if test==0 else m,expected=m)
                for test in range(2) for h,m in zip([-315,-305,-295,-5,5,295,305],[7,7,6,6,4,4,0])]
        self.assertEqual(projection(trials),1)
        for data in [trials[:7],trials[7:],trials[:-1],trials+trials,[]]:
            with self.assertRaises(ValueError):projection(data)
        trials[-1]['mask']=7
        with self.assertRaises(ValueError):projection(trials)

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
