"""Small deterministic geometry, detector and optical counter regression tests."""
from pathlib import Path
import io
from worker import REQUEST,REPLY,DRAW,serve
import tempfile
import unittest
import numpy as np
from frames import Packet,Feed
from optics import Camera,W,H
from detect import decode
from tracking import Monitor,Settings


def vehicle(cam,x,z,confidence=.78,away=.9):
    u,v,d=cam.project([x,0,z])
    w=cam.focal*2/d;h=cam.focal*2.75/d
    return [u-w*.5,v-.76*h,u+w*.5,v+.24*h,confidence,u,v,0.,0.,away]


class LensTests(unittest.TestCase):
    def play(self,paths,times,settings=Settings(),drop=(),low=()):
        sensor=Monitor(settings)
        data=[]
        for i,t in enumerate(times):
            cam=Camera(9.,24.,43.,min(5.,t*.12))
            rows=[]
            for j,route in enumerate(paths):
                if (i,j) in drop:continue
                x,z,heading=route(t)
                rows.append(vehicle(cam,x,z,.15 if (i,j) in low else .8,heading))
            packet=Packet(i,float(t),cam)
            dets=np.array(rows,dtype='f').reshape(-1,10)
            data.append(sensor.sample(packet,dets))
        return data,[e for r in data for e in r.pairs]

    def test_motion(self):
        all_samples,events=self.play([lambda t:(4.,13+.42*t,.91),lambda t:(-4.,37-.42*t,.08)],
                                     [0,5,11,16,21,26,32,38,43,49,56],
                                     drop=[(5,0)],low=[(6,1),(7,1)])
        self.assertEqual(len(events),2)
        self.assertEqual({e.sign for e in events},{1,-1})
        for e in events:
            self.assertAlmostEqual(e.speed,.42,delta=.016)
            self.assertAlmostEqual(e.x,e.sign*4.,delta=.04)
        self.assertEqual(len([l for row in all_samples for l in row.lines]),4)

    def test_queue(self):
        rows,events=self.play([lambda t:(5.,25.,.9),lambda t:(-4.,26.,.05)],range(0,201,5))
        self.assertFalse(events)
        self.assertTrue(all(o.stopped and o.speed<.0001 for f in rows for o in f.objects))
        self.assertEqual(len(rows[-1].objects),2)
        self.assertAlmostEqual(rows[-1].objects[0].x,5.,places=3)
        stale,_=self.play([lambda t:(5.,25.,.9)],range(0,201,5),Settings(stale=True))
        self.assertAlmostEqual(stale[-1].objects[0].x,0.,places=3)

    def test_discontinuity(self):
        data,e=self.play([lambda t:(4.,15+t*.3,.9)],[0,6,12,19,45,50,55,60,65])
        self.assertFalse(e)
        self.assertFalse(data[4].fresh)
        self.assertFalse(data[4].objects)

    def test_one_line_is_not_a_pair(self):
        _,e=self.play([lambda t:(4.,min(25.,15+t*.4),.99)],range(0,155,5))
        self.assertFalse(e)
        _,e=self.play([lambda t:(4.,18.+.25*t,.9)],range(0,91,5),low=[(i,0) for i in range(20)])
        self.assertFalse(e)

    def test_wire(self):
        p=Packet(0,0.,Camera(8.5,23.,43.,-2.5))
        self.assertEqual(Packet.from_bytes(p.header()),p)
        with self.assertRaises(ValueError):Packet.from_bytes(b'OBJ1'+p.header()[4:])
        with self.assertRaises(ValueError):Packet(1,0.,p.camera).validate(p)
        with self.assertRaises(ValueError):Packet(1,5.,Camera(8.5,23.,43.,np.nan)).header()
        with tempfile.TemporaryDirectory() as root:
            f=Path(root)/'mount.csv'
            f.write_text('frame,time,height,pitch,fov,offset,id\n0,0,9,24,43,1,123\n',encoding='ascii')
            with self.assertRaises(ValueError):Feed(root)

    def test_live_pipe(self):
        class Stub:
            def __init__(self):self.samples=0
            def __call__(self,image):
                self.samples+=1
                return np.array([vehicle(cam,4.0,13.0+self.samples*1.1)],dtype='f')
        cam=Camera(9.,24.,43.)
        rgb=np.broadcast_to(np.arange(W,dtype=np.uint8)[None,:,None],(H,W,3)).copy()
        data=io.BytesIO()
        for k in range(12):
            for site in [0,1]:
                data.write(REQUEST.pack(b'CAM3',site)+Packet(k,k*5.,cam).header()+rgb.tobytes())
        data.write(REQUEST.pack(b'CAM3',0)+Packet(12,60.,cam).header()+bytes(H*W*3))
        data.write(b'QUIT');data.seek(0)
        sink=io.BytesIO();worker=Stub()
        serve(worker,data,sink,Settings())
        sink.seek(0)
        self.assertEqual(sink.read(4),b'TDL3')
        self.assertEqual(worker.samples,24)
        for k in range(12):
            for site in range(2):
                reply=REPLY.unpack(sink.read(REPLY.size))
                self.assertEqual(reply[:2],(b'OBS3',k))
                self.assertEqual(reply[2],k*5)
                if k==11:self.assertEqual((reply[5],reply[12]),(1.,0.))
                self.assertEqual(reply[-1],1)
                sink.read(DRAW.size)
        invalid=REPLY.unpack(sink.read(REPLY.size))
        self.assertEqual(invalid[-2:],(-1.,0))
        self.assertEqual(sink.read(),b'')
        with self.assertRaises(EOFError):serve(Stub(),io.BytesIO(b'CAM3'+b'\0'*4),io.BytesIO(),Settings())

    def test_shoulder_and_stopped_vehicle(self):
        path=[lambda t:(9.6,26.2,.95),lambda t:(7.5,23.0,.95)]
        d,events=self.play(path,range(0,120,6),Settings(.65,.15,outer=8.75))
        self.assertEqual(len(d[-1].objects),1)
        self.assertTrue(d[-1].objects[0].stopped)
        self.assertEqual(d[-1].objects[0].sign,1)
        self.assertFalse(events)

    def test_peak(self):
        x=np.zeros((11,56,96),np.float32)
        x[0]=-10.
        self.assertEqual(len(decode(x)),0)
        x[0,34,45]=6
        x[0,34,46]=5
        self.assertEqual(len(decode(x)),1)
        x[0,34,45]=np.nan
        with self.assertRaises(ValueError):decode(x)


if __name__=='__main__':unittest.main()
