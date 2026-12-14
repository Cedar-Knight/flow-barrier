"""Exploratory, image-only guard against one dead gate. No label input.

Runs on recorded detections and camera pose. This is an installation check.
It does not adjust the locked detector, counting lines or trial outcomes.
"""
from __future__ import annotations
import argparse
from collections import deque
import csv
from dataclasses import dataclass,field
from hashlib import sha256
import json
from pathlib import Path
from math import isfinite
import sys
from typing import NamedTuple

LIMIT=12
HORIZON=1024
SENSITIVITY=(4,8,12,16,20)


class Pulse(NamedTuple):
    sign:int
    entry:bool


@dataclass
class Watch:
    pending:deque=field(default_factory=deque)
    first:dict=field(default_factory=dict)
    totals:list=field(default_factory=lambda:[0,0])
    active:int|None=None
    last:float=-1
    longest:int=0

    def push(self,now,arrivals):
        if not isfinite(now) or now<0 or now<=self.last:raise ValueError('camera clock')
        gates=[0,0]
        for event in arrivals:
            if event.sign not in (1,-1):raise ValueError('invalid direction')
            near=(event.sign>0)==event.entry
            gates[0 if near else 1]+=1
        # Use the arrival time, where a controller could actually see the
        # crossing. Never sort by an earlier interpolated event time.
        self.last=now
        while self.pending and self.pending[0]<=now-HORIZON:self.pending.popleft()
        for i,n in enumerate(gates):self.totals[i]+=n
        if min(gates)>0:
            # Simultaneous returns break a run in both possible orders.
            self.active=None
            self.pending.clear()
        elif sum(gates)>0:
            i=int(gates[1]>0)
            if i!=self.active:
                self.pending.clear()
                self.active=i
            self.pending.extend([now]*gates[i])
            self.longest=max(self.longest,len(self.pending))
            for threshold in SENSITIVITY:
                if len(self.pending)>=threshold:self.first.setdefault(threshold,(now,i))
        if len(self.pending)>=LIMIT:return 'far_silent' if self.active==0 else 'near_silent'
        if min(self.totals)<1:return 'insufficient'
        return 'both_seen'


def digest(path):return sha256(path.read_bytes()).hexdigest()


def replay(cache,stream,group,outer):
    """Use public packet metadata and cached image predictions only."""
    import numpy as np
    from frames import Packet,FIELDS
    from optics import Camera
    from tracking import Monitor,Settings
    config=json.loads((cache/'run.json').read_text(encoding='utf8'))
    if not config['captures']:raise ValueError('empty input')
    for entry in config['captures']:
        key=entry['key'];meta=stream/key/'mount.csv'; predictions=cache/(key+'.npz')
        if digest(meta)!=entry['sha_mount'] or digest(predictions)!=entry['output']:raise ValueError('input digest')
        tracker=Monitor(Settings(high=.55,low=.13,outer=outer))
        screen=Watch()
        count=0
        with meta.open(encoding='ascii') as f, np.load(predictions,allow_pickle=False) as rec:
            data=csv.DictReader(f)
            if tuple(data.fieldnames)!=FIELDS:raise ValueError('unexpected channels')
            times=rec['times'];offsets=rec['offsets'];boxes=rec['boxes']
            if len(times)!=entry['frames'] or len(offsets)!=len(times)+1 or offsets[-1]!=len(boxes):
                raise ValueError('bad length')
            for i,(r,t) in enumerate(zip(data,times,strict=True)):
                if int(r['frame'])!=i or float(r['time'])!=t:raise ValueError('clock mismatch')
                pkt=Packet.from_bytes(Packet(i,t,Camera.at(r)).header())
                out=tracker.sample(pkt,boxes[offsets[i]:offsets[i+1]])
                screen.push(float(t),out.lines)
                count+=len(out.pairs)
        alert=screen.first.get(LIMIT)
        yield dict(source=group,clip=key,packets=len(times),last=float(times[-1]),near=screen.totals[0],
                   far=screen.totals[1],pairs=count,longest=screen.longest,
                   review=(('far','near')[alert[1]] if alert else ''),
                   **{'first_'+str(m):screen.first[m][0] if m in screen.first else None for m in SENSITIVITY},
                   predictions=entry['output'],mount=entry['sha_mount'])


def write(rows,path):
    import io
    buf=io.StringIO()
    wr=csv.DictWriter(buf,fieldnames=list(rows[0].keys()),lineterminator='\n')
    wr.writeheader();wr.writerows(rows)
    for r in rows:
        print(r['source'],r['clip'],r['near'],r['far'],r['pairs'],r['longest'],r['review'],r['first_12'])
    data=buf.getvalue().encode('ascii')
    if path.is_file():
        if path.read_bytes()!=data:raise ValueError('different results at '+str(path))
    else:
        path.parent.mkdir(exist_ok=True,parents=True)
        with path.open('xb') as f:f.write(data)


def exercise():
    a,b,c,d=Pulse(1,True),Pulse(-1,False),Pulse(1,False),Pulse(-1,True)
    w=Watch()
    assert w.push(0,[])=='insufficient'
    for i in range(1,41):assert w.push(i,[a if i%2 else c])==('insufficient' if i==1 else 'both_seen')
    assert not w.first and w.totals==[20,20]
    assert w.push(41,[b]*11)==w.push(42,[a,d])=='both_seen'
    assert w.push(43,[b]*11)=='both_seen' and w.push(44,[a])=='far_silent'
    assert w.first[12]==(44,0) and w.push(44+HORIZON,[])=='both_seen'
    assert w.push(1070,[c,d]*6)=='near_silent'
    assert w.push(1071,[a])=='both_seen'
    for k,lines in ((1071,[]),(1070,[]),(float('nan'),[]),(1072,[Pulse(0,True)])):
        try:w.push(k,lines)
        except ValueError:continue
        raise AssertionError('invalid reading')
    q=Watch()
    for i in range(100):q.push(110*i,[a])
    assert q.longest==10 and 12 not in q.first
    print('Passed directional symmetry, ties, gaps, insufficient evidence, timing and clock checks.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',choices=['city','eye03','field01local','field01dense'])
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    exercise()
    if args.source:
        if not args.out:raise ValueError('an explicit output path is required')
        base=Path(__file__).resolve().parents[2]/'build/regional'
        samples=[]
        if args.source=='city':
            v=base/'vision'
            for name in ('units02-dev','units02-holdout'):
                samples+=list(replay(v/'predictions'/name,v/'corpus/camera',name,12.))
        else:
            s=base/'sight/readbacks'/args.source
            samples=list(replay(s/'units02',s/'camera',args.source,8.75))
        write(samples,args.out)
