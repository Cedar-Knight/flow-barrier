"""Offline evaluator. Construct independent denominators from every engine body.

Neither area nor detector availability is required for counting a true passage.
The detector receives no information from this module.
"""
from collections import defaultdict
from dataclasses import dataclass
import json
from typing import NamedTuple
from pathlib import Path
import numpy as np
from frames import Feed
from prepare import body_rows,audit_root,WORK
from records import rows,check,digest


class Crossing(NamedTuple):
    key:int
    sign:int
    start:float
    stop:float
    x:float
    speed:float
    seen:float
    large:bool
    occluded:bool
    articulated:bool
    any_lead_pixels:bool
    any_vehicle_pixels:bool


class Point(NamedTuple):
    frame:int
    time:float
    x:float
    z:float
    heading:float
    keep:int
    large:bool
    occluded:bool
    articulated:bool
    pixels:int
    trailer_pixels:int


class Reference:
    def __init__(self,path,key,verify=True):
        self.key=key
        p=path/'score'/key
        self.audit=json.loads((p/'summary.json').read_text(encoding='utf8'))
        self.feed=Feed(path/'camera'/key)
        if verify:
            check(len(self.feed)==self.audit['frames'] and
                  all(digest(p/k)==h for k,h in self.audit['files'].items()),'Reference integrity')
            self.origin=audit_root(path,key)
        self.exposure=list(rows(p/'audit.csv'))
        self.length=len(self.feed)
        self.times=np.array([pkt.time for pkt in self.feed.ticks])
        boxes=[[] for _ in self.feed.ticks]
        subjects=[[] for _ in self.feed.ticks]
        self.paths=defaultdict(list)
        # A truck cab can be hidden by its own trailer. Track separately
        # whether the cab or any body in the combination has visible pixels.
        roots={};trailers=defaultdict(int)
        for pose,r in zip(body_rows(p/'poses.csv.gz'),body_rows(p/'bodies.csv.gz'),strict=True):
            if r['role']=='2':continue
            check(pose['frame']==r['frame'] and pose['slot']==r['slot'] and pose['track']==r['track'],'Body link')
            if r['role']=='0':roots[(r['frame'],r['track'])]=pose['vehicle']
            if pose['leader']!='0':trailers[(r['frame'],pose['leader'])]+=int(r['pixels'])
        for r in body_rows(p/'bodies.csv.gz'):
            i=int(r['frame']);key=int(r['track'])
            keep=int(r['keep']);eligible=int(r['eligible'])
            if keep:
                boxes[i].append([float(r[k]) for k in 'x0 y0 x1 y1 px py role fz eligible'.split()])
                subjects[i].append((key,float(r['x']),float(r['z']),int(r['clipped']),int(r['occluded']),float(r['length'])))
            if r['role']=='0' and abs(float(r['y']))<3:
                x,z=float(r['x']),float(r['z'])
                if abs(x)<=15 and 3<=z<=75:
                    group=(r['frame'],roots[r['frame'],r['track']])
                    self.paths[key].append(Point(i,self.times[i],x,z,float(r['fz']),keep,
                          float(r['length'])>=7.0,r['occluded']=='1',group in trailers,
                          int(r['pixels']),trailers.get(group,0)))
        self.boxes=[np.asarray(g,dtype=float).reshape(-1,9) for g in boxes]
        self.subjects=[np.asarray(g,dtype=float).reshape(-1,6) for g in subjects]

    def counts(self,cfg):
        references=[];per_frame=np.zeros((self.length,2,3),float)
        active=np.zeros(self.length,int)
        visible=np.zeros(self.length,int)
        for key,items in self.paths.items():
            last=None;start=None;fired=False;section=[]
            for p in items:
                valid=abs(p.heading)>.75 and abs(p.x)<=cfg.outer
                if valid and cfg.begin<=p.z<cfg.end:
                    active[p.frame]+=1;visible[p.frame]+=p.keep
                    direct=0 if p.heading>0 else 1
                    per_frame[p.frame,direct,0]+=1
                    if last and p.frame==last.frame+1:
                        speed=abs(p.z-last.z)/(p.time-last.time)
                        per_frame[p.frame,direct,1]+=int(speed<cfg.slow)
                        per_frame[p.frame,direct,2]+=speed
                if last is None or p.frame!=last.frame+1 or not valid or abs(last.heading)<=.75 or (
                        p.heading*last.heading<0 or abs(last.x)>cfg.outer):
                    last=p
                    start=None;section=[]
                    continue
                if not fired:
                    sign=1 if p.heading>0 else -1
                    entry=cfg.near if sign>0 else cfg.far
                    exit=cfg.far if sign>0 else cfg.near
                    if start is None and (last.z-entry)*sign<0<=(p.z-entry)*sign:
                        alpha=(entry-last.z)/(p.z-last.z)
                        start=last.time+alpha*(p.time-last.time)
                        section=[last]
                    if start is not None:
                        section.append(p)
                        if (last.z-exit)*sign<0<=(p.z-exit)*sign:
                            alpha=(exit-last.z)/(p.z-last.z)
                            stop=last.time+alpha*(p.time-last.time)
                            x=last.x+alpha*(p.x-last.x)
                            check(stop>start,'Invalid crossing')
                            references.append(Crossing(key,sign,start,stop,x,(cfg.far-cfg.near)/(stop-start),
                                sum(a.keep for a in section)/len(section),p.large,any(a.occluded for a in section),
                                any(a.articulated for a in section),any(a.pixels>0 for a in section),
                                any(a.pixels+a.trailer_pixels>0 for a in section)))
                            fired=True
                last=p
        return sorted(references,key=lambda q:q.stop),per_frame,active,visible

    def perfect(self):
        """Synthetic image-space ceiling from accepted boxes. Only used for diagnostics."""
        for b in self.boxes:
            yield np.column_stack((b[:,:4],np.ones(len(b)),b[:,4:6],b[:,6]==2,b[:,6]==1,b[:,7]>0)).astype(np.float32)
