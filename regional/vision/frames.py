"""Public RGB + clock + mount protocol. All image positions use top-left origin."""
from dataclasses import dataclass
from pathlib import Path
import csv
import struct
import numpy as np
from optics import W,H,BYTES,Camera

FIELDS=('frame','time','height','pitch','fov','offset')
PACKET=struct.Struct('<4sIdffff')


@dataclass(frozen=True)
class Packet:
    frame: int
    time: float
    camera: Camera

    def validate(self,previous=None):
        c=self.camera
        if not (0<=self.frame<10**7 and 0<=self.time<1e9 and 2<=c.height<=30 and
                0<c.pitch<=70 and 15<c.fov<=100 and abs(c.offset)<=12 and
                c.width==W and c.height_px==H):raise ValueError('Optical parameters')
        if previous is not None and not (self.frame==previous.frame+1 and self.time>previous.time):
            raise ValueError('Restart or unsynchronised clock')
        return self

    def header(self):
        self.validate()
        cam=self.camera
        return PACKET.pack(b'CAM1',self.frame,self.time,cam.height,cam.pitch,cam.fov,cam.offset)

    @classmethod
    def from_bytes(cls,buf):
        code,index,t,h,p,v,o=PACKET.unpack(buf)
        if code!=b'CAM1':raise ValueError('Packet')
        return cls(index,t,Camera(h,p,v,o)).validate()


class Feed:
    """Offline replay of exactly the same byte layout sent to the worker."""
    def __init__(self,folder):
        path=Path(folder)
        with (path/'mount.csv').open('r',encoding='ascii') as file:
            r=csv.DictReader(file)
            if tuple(r.fieldnames)!=FIELDS:raise ValueError('Unexpected input channel')
            self.ticks=[]
            for i,row in enumerate(r):
                if int(row['frame'])!=i or len(row)!=len(FIELDS):raise ValueError('Frame order')
                p=Packet(i,float(row['time']),Camera.at(row))
                # Round to exactly the same camera precision as the live wire.
                p=Packet.from_bytes(p.header())
                self.ticks.append(p.validate(self.ticks[-1] if i else None))
        if not self.ticks or (path/'rgb.raw').stat().st_size!=len(self.ticks)*BYTES:
            raise ValueError('Cannot replay a partial sensor packet')
        self.raw=np.memmap(path/'rgb.raw',dtype=np.uint8,mode='r',shape=(len(self.ticks),H,W,3))

    def __len__(self):return len(self.ticks)

    def __getitem__(self,index):
        return self.ticks[index],self.raw[index,::-1]
