"""Replay instrument-local detections at four sampling schedules.

Uses the same tracker and digital filters as the shipping worker. Optional
full check in the standalone mod's Python, no game and no raw RGB required.
See sampling.md for the fixed exposure clocks and interpretation.
"""
from __future__ import annotations
import argparse
from bisect import bisect_right
from collections import defaultdict
import csv
from dataclasses import replace
from io import StringIO
from pathlib import Path
import struct
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/'vision')]
from ballots import SITES, Rule, decide, FIELDS, END
from replicate import DATA, read, fingerprint, ensure, rows, ints
from rate_check import optics_check
from replay_check import CONFIRMED, groups, inspect_wire, stamped
import numpy as np
from scipy.optimize import linear_sum_assignment
from frames import Packet, FIELDS as MOUNT
from optics import Camera
from worker import Station, TRIAL_LIMIT
from tracking import Monitor, Settings

MODES=['all','even','odd','quiet','idle']
DEST=HERE/'field_rate'
PACK=struct.Struct('<17f')


class Measure(Monitor):
    """Keep a copy of the finished passages without altering the worker."""
    def __init__(self,settings):
        super().__init__(settings)
        self.events=[]
        self.silent=0
        self.free=0
        self.candidates=[]

    def points(self,packet,dets):
        data=super().points(packet,dets)
        self.silent=self.silent+1 if len(data[0])==0 else 0
        self.candidates.append(len(data[0]))
        return data

    def sample(self,packet,dets):
        obs=super().sample(packet,dets)
        self.events.extend(obs.pairs)
        self.free=self.free+1 if not self.local else 0
        return obs

    def skip(self,mode,i,t,previous_skipped):
        if mode=='all':return False
        if mode in ('even','odd'):return i%2!=int(mode=='odd')
        ensure(mode in ('quiet','idle'),'schedule')
        asleep=self.silent if mode=='quiet' else self.free
        return (not previous_skipped and asleep>=2 and not self.local and
                self.last is not None and t-self.last.time<=8.)


def capture(feed,clip):
    key=clip['key']
    meta=feed/'camera'/key/'mount.csv'
    file=feed/'units02'/(key+'.npz')
    ensure(fingerprint(meta)==clip['sha_mount'] and fingerprint(file)==clip['output'],'input changed')
    with np.load(file,allow_pickle=False) as saved:
        offsets,boxes,times=(saved[n] for n in ('offsets','boxes','times'))
    n=clip['frames']
    ensure(len(times)==n==len(offsets)-1 and len(boxes)==clip['detections'] and
           boxes.shape[1:]==(10,) and offsets.dtype.kind in 'ui' and offsets[0]==0 and
           np.all(offsets[1:]>=offsets[:-1]) and offsets[-1]==len(boxes),'detector archive')
    result=[]
    for i,(m,t) in enumerate(zip(rows(meta),times,strict=True)):
        ensure(tuple(m)==MOUNT and int(m['frame'])==i and float(m['time'])==t,'mount clock')
        a=Packet(i,float(t),Camera.at(m))
        pt=Packet.from_bytes(a.header()).validate(result[-1][0] if i else None)
        result.append((pt,boxes[offsets[i]:offsets[i+1]]))
    return result


def measure(view,mode,settings):
    # Whether to skip the next call is decided before looking at its detections.
    station=Station(settings)
    observer=Measure(settings)
    station.track=observer
    times=[];packets=[];sent=[];previous=False
    for i,(tick,boxes) in enumerate(view):
        previous=observer.skip(mode,i,tick.time,previous)
        if previous:continue
        pkt=replace(tick,frame=len(times))
        values=PACK.pack(*station.read(pkt,boxes,True))
        times.append(pkt.time);packets.append(PACK.unpack(values)+(0.,));sent.append(i)
    if mode=='quiet':ensure(min(observer.candidates)>0,'inspect reason for quiet scheduling')
    return times,packets,sent,observer.events


def reconcile(measured,actual):
    times,values,indices,_=measured
    ensure(indices==list(range(len(actual))),'incomplete reference')
    for t,a,r in zip(times,values,actual,strict=True):
        ensure(t==float(r['t']) and float(r['model_ms'])>=0,'not a valid image')
        expected=PACK.pack(*[float(r[k]) for k in FIELDS[:-1]])
        ensure(PACK.pack(*a[:17])==expected,'optical bit mismatch at '+str(t))


def assignment(truth,pred):
    if not truth or not pred:return {}
    p=np.array([[p.sign,p.stop,p.x] for p in pred])[None,:,:]
    q=np.array([[float(e[k]) for k in ('sign','stop','x')] for e in truth])[:,None,:]
    direction,dt,dx=np.abs(p-q).transpose(2,0,1)
    cost=(dt/12)**2+(dx/2.25)**2
    cost[(direction>0)|(dt>12)|(dx>2.25)]=1e6
    i,j=linear_sum_assignment(cost)
    return {int(a):int(b) for a,b in zip(i,j) if cost[a,b]<1e6}


def propose(streams,current,cutoffs):
    votes=[Rule() for _ in streams]
    calls=[]
    for record,limits in zip(current,cutoffs,strict=True):
        t,width,busy=ints(record,'frame width moving')
        ensure(t==int(limits['t']),'control clock')
        if t>=END:break
        local=[];stamps=[]
        for j,(times,messages,*_) in enumerate(streams):
            cap=limits[SITES[j]+'_at']
            idx=bisect_right(times,float(cap))-1 if cap else -1
            if idx>=0:
                stamp,packet=times[idx],messages[idx]
                ensure(stamp<=float(cap)<=t,'causal receipt')
            else:stamp=packet=None
            local.append(votes[j].assess(t,stamp,packet,width,bool(busy)))
            stamps.append(stamp)
        live,split,why=decide(local,width,bool(busy))
        calls.append((t,width,busy,int(live),split,why,stamps))
    return calls


def make(name,plan,stats,only_all):
    job=next(j for j in plan['jobs'] if j['name']==name)
    base=DATA/name
    feed=DATA/'readbacks'/name
    truth=feed/'native'
    proof=read(base/'proof.json')
    recorded=inspect_wire(base,proof,feed,plan)
    stamped(truth,read(truth/'metrics.json'))
    stamped(base/'shutter',read(base/'shutter/summary.json'))
    original=defaultdict(list)
    for row in rows(base/'optical.csv'):original[ints(row,'round site')].append(row)
    accepted=groups(truth/'reference.csv','site')
    shutter=groups(base/'shutter/commands.csv','round')
    specs=Settings(plan['high'],plan['low'],outer=TRIAL_LIMIT)
    for i,case in enumerate(job['cases'],1):
        folder=base/f"run-{i:02d}-{case['profile']}"
        current=rows(folder/'decisions.csv')
        cutoffs=rows(folder/'votes.csv')
        identity=[name,i,case['method'],case['profile']]
        sites=[f'r{i:02d}s{j}' for j in range(case['size'])]
        views=[capture(feed,recorded[k]) for k in sites]
        for mode in MODES[:1] if only_all else MODES:
            samples=[measure(view,mode,specs) for view in views]
            calls=propose(samples,current,cutoffs)
            for j,(key,stream) in enumerate(zip(sites,samples,strict=True)):
                if mode=='all':reconcile(stream,original[i,j])
                times,_,sent,det=stream
                true=accepted[key]
                found=assignment(true,det)
                if mode=='all':
                    linked={int(v['idx']):int(v['matched']) for v in true if v['matched']}
                    ensure(linked==found,'different original passage count')
                stats['feeds'].append([*identity,mode,j,len(views[j]),len(sent),len(true),len(det),len(found),
                                       ' '.join(map(str,sent))])
                inverse={b:a for a,b in found.items()}
                for index,hit in enumerate(det):
                    stats['events'].append([*identity,mode,j,index,hit.sign,float(hit.stop),float(hit.x),
                                           inverse.get(index,'')])
            truthrows=shutter[str(i)]
            ensure(len(calls)==END//128 and len(truthrows)>=len(calls),'decision horizon')
            for (t,width,busy,ok,split,reason,stamps),actual,ref in zip(calls,current[:len(calls)],truthrows[:len(calls)],strict=True):
                ensure((t,width)==ints(ref,'t width'),'physical record clock')
                use=bool(t and not busy)
                ensure(use==bool(int(ref['include'])),'score set')
                if mode=='all':
                    ensure((ok,split)==ints(actual,'usable policy')==ints(ref,'live_usable live'),'changed field decision')
                stats['polls'].append([*identity,mode,t,width,busy,int(use),ok,split,reason,
                        int(ref['truth']),int(ref['live']),*stamps,*['']*(5-len(stamps))])
        print(*identity,'verified',sum(map(len,views)),'images',flush=True)


def document(table,head):
    stream=StringIO(newline='')
    writer=csv.writer(stream,lineterminator='\n')
    writer.writerow(head.split())
    writer.writerows(table)
    return stream.getvalue().encode('ascii')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--all-frames-only',action='store_true')
    args=parser.parse_args()
    ensure(not (args.write and args.all_frames_only),'full audit before publication')
    plan=read(HERE/'matrix.json')
    optics_check(plan)
    tables={'feeds':[],'events':[],'polls':[]}
    for name in CONFIRMED:make(name,plan,tables,args.all_frames_only)
    if args.all_frames_only:return
    heads={'feeds':'site eligible retained reference predicted matched indices',
           'events':'site event sign stop x linked',
           'polls':'t width busy include usable split reason physical live w e m1 m2 m3'}
    ensure(len(tables['feeds'])==27*len(MODES) and len(tables['polls'])==12*42*len(MODES),'incomplete frame experiment')
    if args.write:DEST.mkdir(parents=True,exist_ok=True)
    for name,items in tables.items():
        for prefix in ('','idle-'):
            dest=DEST/(prefix+name+'.csv')
            part=[item for item in items if (item[4]=='idle')==bool(prefix)]
            b=document(part,'session round method profile mode '+heads[name])
            if args.write and not dest.exists():
                with dest.open('xb') as f:f.write(b)
            ensure(dest.read_bytes()==b,'sample table mismatch '+dest.name)
    print('Verified all exposures, alternate phases and both adaptive schedules.')


if __name__=='__main__':main()
