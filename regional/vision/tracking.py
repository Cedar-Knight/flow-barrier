"""Local optical tracks in the surveyed road plane. No identity crosses cameras.

The two association passes borrow ByteTrack's high / low confidence idea.
Geometry, motion model, matching cost and line logic are specific to this view.
All times are simulation reference frames. Coordinates are metres.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass,field
from math import copysign,isfinite
from typing import NamedTuple
import numpy as np
from scipy.optimize import linear_sum_assignment


@dataclass(frozen=True)
class Settings:
    high: float=.28
    low: float=.09
    near: float=20.
    far: float=30.
    begin: float=14.
    end: float=40.
    outer: float=12.
    max_gap: float=16.
    slow: float=.10
    stale: bool=False

    def __post_init__(self):
        if not (.045<=self.low<self.high<1 and 0<self.begin<=self.near<self.far<=self.end<=60
                and 1<=self.outer<=22 and .5<=self.max_gap<=32 and 0<self.slow<.5):
            raise ValueError('Optical gates')


class Passage(NamedTuple):
    key:int
    sign:int
    start:float
    stop:float
    x:float
    speed:float
    quality:float


class Observation(NamedTuple):
    # These tokens and sample coordinates stay local. The control output never
    # includes the token, a box, a trajectory or a game identifier.
    key:int
    index:int
    x:float
    z:float
    speed:float
    sign:int
    stopped:bool
    quality:float


class Transition(NamedTuple):
    key:int
    sign:int
    entry:bool
    time:float


class Reading(NamedTuple):
    objects:list[Observation]
    pairs:list[Passage]
    lines:list[Transition]
    quality:float
    fresh:bool


@dataclass
class Track:
    key:int
    t:float
    x:float
    z:float
    width:float
    score:float
    park:float
    trailer:float
    away:float
    side:int
    vx:float=0.
    vz:float=0.
    n:int=1
    recent:deque=field(default_factory=lambda:deque(maxlen=5))
    first:dict=field(default_factory=dict)
    fired:set=field(default_factory=set)
    done:bool=False

    @property
    def sign(self):
        if self.vz>.14:return 1
        if self.vz<-.14:return -1
        if abs(self.away-.5)>.36:return 1 if self.away>.5 else -1
        return self.side

    def measure(self,t,det,k,setup,events,lines):
        old_t=self.t;old_z=self.z;old_x=self.x
        x,z,w,confidence,park,trailer,away,side=det
        dt=t-self.t
        pred=self.z+self.vz*dt
        alpha=.94 if self.n<3 else .80
        self.x+=.78*(x-self.x)
        self.z=pred+alpha*(z-pred)
        # Filter the short time baseline using two separated positions. With
        # missing frames, never substitute nominal FPS for the measured clock.
        self.recent.append((t,self.x,self.z))
        while len(self.recent)>2 and self.recent[1][0]<t-16:self.recent.popleft()
        t0,x0,z0=self.recent[0]
        self.vx=max(-.18,min(.18,(self.x-x0)/(t-t0)))
        rate=(self.z-z0)/(t-t0)
        fast=(self.z-old_z)/dt
        self.vz=min(1.25,max(-1.25,.58*rate+.42*fast))
        self.t=t;self.n+=1
        self.width+=.35*(w-self.width)
        self.score+=.25*(confidence-self.score)
        self.park+=.23*(park-self.park)
        self.trailer+=.23*(trailer-self.trailer)
        self.away+=.23*(away-self.away)
        self.side=int(side)
        if abs(self.x)>setup.outer or self.done:return
        for sign in (1,-1):
            a,b=(setup.near,setup.far) if sign==1 else (setup.far,setup.near)
            for pos,entry in ((a,True),(b,False)):
                if not (sign*(old_z-pos)<0<=sign*(self.z-pos)):continue
                u=(pos-old_z)/(self.z-old_z)
                when=old_t+u*dt
                if (sign,entry) not in self.fired:
                    self.fired.add((sign,entry))
                    lines.append(Transition(self.key,sign,entry,when))
                if entry:
                    self.first.setdefault(sign,when)
                elif sign in self.first and self.n>=3:
                    start=self.first[sign]
                    if when<=start:continue
                    velocity=(setup.far-setup.near)/(when-start)
                    if velocity<=1.35 and self.trailer<.72:
                        events.append(Passage(self.key,sign,start,when,old_x+(self.x-old_x)*u,velocity,self.score))
                        self.done=True

    def observe(self,idx,setup):
        if self.n<2 or abs(self.x)>setup.outer or not setup.begin<=self.z<setup.end:return None
        if self.trailer>=.72 or (self.park>.65 and abs(self.vz)<.065):return None
        return Observation(self.key,idx,self.x,self.z,abs(self.vz),self.sign,
                           abs(self.vz)<setup.slow,self.score)


class Monitor:
    def __init__(self,settings=Settings()):
        self.cfg=settings
        self.local=[]
        self.serial=0
        self.last=None
        self.initial=None

    def points(self,packet,dets):
        cam=packet.camera
        if self.initial is None:self.initial=cam
        if self.cfg.stale:cam=self.initial
        if dets.ndim!=2 or dets.shape[1]!=10 or not np.isfinite(dets).all():raise ValueError('Detection packet')
        x,z=cam.intersect(dets[:,5:7]).T
        size=(dets[:,2]-dets[:,0])*np.hypot(z,cam.height)/cam.focal
        ix=np.flatnonzero((dets[:,4]>=self.cfg.low)&(np.abs(x)<=self.cfg.outer+1.)&
                          (z>=self.cfg.begin-6)&(z<self.cfg.end+12)&(size>.35)&(size<13.))
        return ix,np.column_stack((x,z,size,dets[:,4],dets[:,7:10],np.where(x>cam.offset,1.,-1.)))[ix]

    def associate(self,now,boxes):
        if not len(self.local) or not len(boxes):return {}
        # Predict through a short gap only. Scale lateral tolerance by distance.
        m=np.array([[t.x,t.z,t.width,t.vx,t.vz,now-t.t,t.n,t.away,t.sign] for t in self.local])
        x,z,size,vx,vz,dt,n,away,direction=m.T[:,:,None]
        u,v,scale,score,_,_,angle,_=boxes.T[:,None,:]
        initial=n<2
        prediction=np.where(initial,direction*.25,vz)
        dx=np.abs(u-x-vx*dt)
        dz=np.abs(v-z-prediction*dt)
        span=np.abs(np.log(scale/size))
        gapx=1.35+.019*z+.055*dt
        gapz=1.45+.042*z+np.where(initial,.79,.39)*dt
        penalty=.37*np.abs(angle-away)+.31*span+.14*(1-score)
        cost=1.20*dx/gapx+dz/gapz+penalty
        impossible=(dx>gapx)|(dz>gapz)|(np.abs(v-z)>dt*1.35+1.9)|(cost>1.74)
        cost[impossible]=1e5
        taken={}
        high=boxes[:,3]>=self.cfg.high
        for strong in (True,False):
            rows=np.asarray([i for i in range(len(self.local)) if i not in taken],dtype=int)
            cols=np.flatnonzero(high==strong)
            if not len(rows) or not len(cols):continue
            a,b=linear_sum_assignment(cost[rows[:,None],cols])
            for i,j in zip(rows[a],cols[b]):
                if cost[i,j]<(1.74 if strong else 1.35):taken[i]=j
        return taken

    def sample(self,packet,detections):
        packet.validate(self.last)
        t=packet.time
        if self.last is None or t-self.last.time>self.cfg.max_gap:
            self.local=[]
        self.local=[a for a in self.local if t-a.t<=self.cfg.max_gap]
        seq,data=self.points(packet,detections)
        matches=self.associate(t,data)
        outstanding=set(matches.values())
        objects=[];pairs=[];lines=[]
        for i,j in matches.items():
            track=self.local[i]
            track.measure(t,data[j],j,self.cfg,pairs,lines)
            obj=track.observe(int(seq[j]),self.cfg)
            if obj:objects.append(obj)
        for j,det in enumerate(data):
            if j not in outstanding and det[3]>=self.cfg.high:
                self.serial+=1
                local=Track(self.serial,t,*det)
                local.recent.append((t,local.x,local.z))
                self.local.append(local)
        fresh=self.last is not None and t-self.last.time<=self.cfg.max_gap
        quality=sum(o.quality for o in objects)/len(objects) if objects else 0.
        self.last=packet
        return Reading(objects,pairs,lines,quality,fresh)
