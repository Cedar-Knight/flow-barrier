"""Rebuild every vote from its own aggregate inputs, without .NET or Unity.

The image branch has no access to trip, pose, shutter or request tables.
Only the separate physical reference reads the native trajectories. Recorded
decision targets are inspected after replay. The recorded choice of delivered
packet is needed because the optical worker has variable asynchronous latency.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import csv
import json
from math import isclose, isfinite
from pathlib import Path
import struct
from replicate import HERE, DATA, read, rows, ensure, fingerprint, ints

SITES=('w','e','m1','m2','m3')
POSITIONS=(-36,36,-18,0,18)
DIRECTION=('f','b')
VARS=('pairs','in','out','stock','stopped')
FIELDS=('span','valid','gap')+tuple(k+'_'+s for s in DIRECTION for k in VARS+('speed','quality'))+('model_ms',)
CONFIRM=('valid','vote','streak','f','b','room_f','room_b','conf')
STEP=128
END=5376
PACK=struct.Struct('<f')
REGISTRY=HERE/'matrix.json'
REPORT=HERE/'evidence/ballots.json'


def single(x):
    return PACK.unpack(PACK.pack(float(x)))[0]


def feed(directory):
    units=defaultdict(dict)
    last={}
    with (directory/'optical.csv').open(encoding='utf-8-sig',newline='') as f:
        for v in csv.DictReader(f):
            ch=ints(v,'round site')
            stamp=v['t']
            ensure(float(stamp)>last.get(ch,-1) and int(v['frame'])==len(units[ch]),'optical frame order')
            fields=tuple(float(v[k]) for k in FIELDS)
            ensure(all(map(isfinite,fields)) and len(fields)==18,'missing aggregate')
            units[ch][stamp]=fields
            last[ch]=float(stamp)
    return dict(units)


def reference(folder,count):
    # This comparator has no camera. Independently build the inputs it would
    # have sent using the two crossings and 16-frame movements for each user.
    acc=defaultdict(lambda:[[0]*4 for _ in DIRECTION])
    checks=defaultdict(lambda:[0,0])
    current={}
    prev_t={}
    orientation={}
    with (folder/'reference.csv').open(encoding='utf-8-sig',newline='') as f:
        for item in csv.DictReader(f):
            t,i,d=ints(item,'t trip d')
            x=single(item['x'])
            ensure(d in (0,1) and d==orientation.setdefault(i,d),'inconsistent direction')
            a=current.setdefault(i,[None]*16)
            previous=a[(t-1)%16];earlier=a[t%16]
            a[t%16]=x
            ensure(t==prev_t.get(i,t-1)+1,'pose gap')
            prev_t[i]=t
            if previous is None:continue
            bucket=(t+STEP-1)//STEP
            for j,middle in enumerate(POSITIONS):
                # A single update may cross both lines.
                if max(previous,x)<middle-11 or min(previous,x)>=middle+15:continue
                rec=acc[j,bucket][d]
                for k,boundary in enumerate((middle-5,middle+5) if d==0 else (middle+5,middle-5)):
                    if (previous<boundary<=x if d==0 else x<=boundary<previous):
                        dates=checks[j,i]
                        ensure(not dates[k] and (k==0 or dates[0]),'duplicate or out-of-order gate')
                        dates[k]=t
                        rec[k]+=1
                if middle-11<=x<middle+15:
                    ensure(earlier is not None,'short motion history')
                    rec[2]+=1
                    rec[3]+=abs(x-earlier)<single(.1)*16
    ensure(set(current)==set(range(count)) and len(checks)==count*5,'missing physical trip')
    ensure(all(1<=entry<=leave for entry,leave in checks.values()),'unobserved physical exit')
    def at(j,t):
        ensure(t and t%STEP==0,'physical counter stamp')
        fields=[STEP,STEP,1]
        for ent,ex,stock,low in acc[j,t//STEP]:
            # Normalized speed and quality do not enter the load, room or
            # confidence formulas. Preserve only the quantities they consume.
            fields.extend((ex,ent,ex,stock/STEP,single(low/max(1,stock)),0,0))
        return tuple(fields)+(0,)
    return at


@dataclass(frozen=True)
class Vote:
    reason: str
    sign: int=0
    streak: int=0
    left: float=0.
    right: float=0.
    receive_in: float=0.
    receive_out: float=0.
    confidence: float=0.

    @property
    def valid(self):
        return self.reason=='fresh'

    def components(self):
        return (int(self.valid),self.sign,self.streak,self.left,self.right,
                self.receive_in,self.receive_out,self.confidence)

    def site(self,x,at,packet):
        current=None if not at else float(at)
        partial=[] if not packet else [int(packet[3]),int(packet[10]),round(packet[6],4),round(packet[13],4)]
        return [x,self.reason,None if current is None else round(current,3),self.sign,self.streak,
                *[round(v,5) for v in self.components()[3:]],*partial]


class Rule:
    def __init__(self):
        self.last=-1
        self.level=0
        self.pressures=None

    def assess(self,tick,stamp,sample,lanes,busy):
        reason=None
        if sample is None:reason='missing'
        elif stamp>tick:reason='ahead'
        elif tick-stamp>28:reason='old'
        elif sample[-1]<0:reason='unavailable'
        elif sample[1]<104:reason='short'
        elif sample[2]>21:reason='gap'
        elif stamp<=self.last:reason='repeat'
        if reason:
            self.pressures=None
            self.level=0
            return Vote(reason)
        self.last=stamp
        current=[];room=[]
        for k,n in ((3,lanes),(10,4-lanes)):
            through,inbound,outbound,stock,stopped=sample[k:k+5]
            current.append(.6*through+.2*(inbound+outbound)+stock*(.45+1.1*stopped))
            room.append(max(0,1-stock*(.45+.55*stopped)/(4*n)))
        if self.pressures is not None:
            current=[(1-.68)*old+.68*new for old,new in zip(self.pressures,current)]
        self.pressures=current
        p,q=current
        conf=sample[1]/128*(1-(tick-stamp)/64)
        sign=0
        if not busy:
            if lanes==2:
                if min(p,q)<2.05 and max(p,q)>=2.75 and abs(p-q)>=max(1.65,.32*(p+q)):
                    sign=1 if p>q else -1
            else:
                bigger,smaller=(p,q) if lanes==3 else (q,p)
                if bigger>smaller+1 and smaller<2.5:sign=lanes-2
        increment=0 if busy else sign-(lanes-2)
        self.level=(self.level+increment if increment*self.level>0 else increment)
        return Vote('fresh',sign,self.level,p,q,*room,conf)


def decide(votes,lanes,busy):
    n=len(votes)
    valid=[v for v in votes if v.valid]
    live=len(valid)>=(4 if n==5 else n)
    if busy:return live,lanes,'moving'
    if not live:return False,lanes,'coverage'
    persistent=[v for v in valid if abs(v.streak)>=2]
    if lanes!=2:
        if len(persistent)>=(3 if n==5 else 1):return True,2,'return'
        return True,lanes,'keep'
    support=Counter(v.sign for v in persistent if v.confidence>=.5)
    for sign in (1,-1):
        if support[sign]<(4 if n==5 else n):continue
        if n==1:return True,lanes+sign,'local'
        if any(v.sign==-sign for v in valid):return True,lanes,'conflict'
        receiving=votes[int(sign>0)]
        room=receiving.receive_in if sign>0 else receiving.receive_out
        if (n==5 and receiving.confidence<.5) or room<.2:return True,lanes,'space'
        return True,lanes+sign,'joint'
    if len({v.sign for v in valid}-{0})>1:return True,lanes,'conflict'
    if any(v.sign for v in valid):return True,lanes,'pending'
    return True,lanes,'balance'


def packet_audit(station,expected,note):
    for field,value in zip(CONFIRM,station.components(),strict=True):
        recorded=float(expected[note+'_'+field])
        ensure(isclose(recorded,value,rel_tol=2e-6,abs_tol=2e-6),
               f"expected {recorded}, got {value} at {expected['t']} for {note}_{field}")


def run_case(base,case,job,number,source,proof):
    p=base/f"run-{number:02d}-{case['profile']}"
    mode='engine' if source is None else 'camera'
    n=case['size']
    ensure(mode==proof['measurement'] and n==proof['sites'],'measurement type')
    for file in ('decisions','votes','changes')+(('reference',) if mode=='engine' else ()):
        ensure(fingerprint(p/(file+'.csv'))==proof['files'][file],'changed '+file)
    if mode=='engine':
        ensure(n==5,'wrong counter array')
        packet=reference(p,proof['trips_per_arm'])
    else:
        def packet(j,stamp):return source[number,j][stamp]
    times=rows(p/'votes.csv')
    decisions=rows(p/'decisions.csv')
    transfers=[ints(u,'old new closed opened') for u in rows(p/'changes.csv')]
    ensure(len(times)==proof['last']//STEP+1,'unexpected decision count')
    position=[(job['slot']-2)*18] if n==1 else POSITIONS[:n]
    station=[Rule() for _ in position]
    timeline=[];issued=[];counts=Counter()
    for index,(v,a) in enumerate(zip(times,decisions,strict=True)):
        t=index*STEP
        ensure(t==int(v['t'])==int(a['frame']),'time order')
        # Use only the already-visible actuator state at the current tick.
        before=[tr for tr in transfers if tr[2]<t]
        pending=before[-1] if before and before[-1][3]>=t else None
        width=(pending[0] if pending else before[-1][1] if before else 2)
        state='end' if t>=END else 'hold' if pending else 'sensor'
        votes=[];points=[]
        for j,label in enumerate(SITES):
            stamp=v[label+'_at']
            if j>=n:
                ensure(not stamp,'unused address')
                if j<2:packet_audit(Vote('missing'),v,label)
                continue
            if mode=='engine':ensure(stamp==(str(t) if t else ''),'counter arrival')
            sample=packet(j,stamp if mode=='camera' else t) if stamp else None
            observed=station[j].assess(t,float(stamp) if stamp else None,sample,width,bool(pending))
            if j<2:packet_audit(observed,v,label)
            votes.append(observed)
            points.append(observed.site(position[j],stamp,sample))
            if t:counts[observed.reason]+=1
        usable,target,why=decide(votes,width,bool(pending))
        if t>=END:order=2;why='end'
        else:order=pending[1] if pending else target
        if not pending and order!=width:issued.append((t,width,order))
        expect=(t,width,int(bool(pending)),int(usable),target,order)
        ensure(expect==ints(a,'frame width moving usable policy target') and state==a['source'],
            f"{base.name} round {number} tick {t} replay {expect} {state} vs {a}")
        timeline.append([t,width,state,int(usable),target,order,why,sorted(points)])
    ensure(issued==[(a[2],a[0],a[1]) for a in transfers],'actuation mismatch')
    ensure(len(proof['future_rejected'])==counts['ahead'],'future sample mismatch')
    ensure(sum(z[3] for z in timeline)==proof['usable'],'coverage mismatch')
    return timeline,counts


def summarize(timelines,method,inputs):
    rows=[z for k,v in timelines.items() if k[2]==method for z in v]
    issued=[z for z in rows if z[2]!='hold' and z[1]!=z[5]]
    gains=[z for z in issued if z[1]==2]
    def margin(z):
        # A single station has only local room. Its local margin is reported
        # as a diagnostic, never called a receiving-end measurement.
        index=-1 if z[5]==3 else 0
        return z[7][index][7 if z[5]==3 else 8]
    coupled=[z for z in gains if z[6]=='joint']
    ensure(all(margin(z)>=.2 for z in coupled),'receiver below margin')
    return dict(steps=len(rows),issued=len(issued),gains=len(gains),receiver_confirmed=len(coupled),
            room_min=min(map(margin,coupled),default=None),
            local_only=len(gains)-len(coupled),open_signals=dict(Counter(z[6] for z in rows if z[2]=='sensor')),
            packet_status=dict(inputs),usable=sum(z[3] for z in rows),receiving_site_checked=bool(coupled))


def verify_runs(sessions=None):
    plan=read(REGISTRY)
    jobs=[j for j in plan['jobs'] if not sessions or j['name'] in sessions]
    ensure(len(jobs)==(len(sessions) if sessions else 15),'session selection')
    traces={};inputs=defaultdict(Counter);files={}
    for job in jobs:
        name=job['name'];path=DATA/name
        proof=read(path/'verified.json')[name]
        files[name]=fingerprint(path/'verified.json')
        ensure(not proof['cancelled'] and len(proof['rounds'])==len(job['cases']),'unfinished trial')
        if job['design']=='counters':
            ensure(proof['optical'] is None and not (path/'optical.csv').exists(),'optical feed in reference')
            devices=None
        else:
            ensure(proof['optical']==fingerprint(path/'optical.csv'),'changed images')
            devices=feed(path)
            ensure(set(devices)=={(i,j) for i,spec in enumerate(job['cases'],1)
                   for j in range(spec['size'])},'unassigned active site')
        for i,case in enumerate(job['cases'],1):
            method=case['method']
            key=name,i,method
            record,freq=run_case(path,case,job,i,devices,proof['rounds'][i-1])
            traces[key]=record
            inputs[method].update(freq)
    stats={method:summarize(traces,method,c) for method,c in inputs.items()}
    check=dict(matrix=fingerprint(REGISTRY),script=fingerprint(Path(__file__)),
               sessions=files,pairs=len(traces),methods=stats,
               steps=sum(v['steps'] for v in stats.values()),issued=sum(v['issued'] for v in stats.values()))
    return traces,check


def self_test():
    def test(s,v):
        return Vote('fresh',s,v,receive_in=1,receive_out=1,confidence=.9)
    yes,no,wait=test(1,2),test(-1,-2),test(0,0)
    missing=Vote('missing')
    weak=Vote('fresh',1,2,receive_in=.19,confidence=.9)
    for stations,answer in (
        ([yes],3),([yes,yes],3),([yes,no],2),([yes,weak],2),
        ([yes]*4+[test(-1,-1)],2),([yes]*4+[missing],3),([yes,missing]+[yes]*3,2),
        ([yes]*3+[wait,wait],2),([yes,weak]+[yes]*3,2),([no]*5,1),([missing],2)):
        ensure(decide(stations,2,False)[1]==answer,'quorum test')
        ensure(decide(stations,2,True)[1]==2,'movement test')
    for n in (1,2,5):
        q=Rule()
        sample=[128,128,5,6,6,6,1,.3,.4,1,0,0,0,.1,0,.7,1,13]
        first=q.assess(128,120,sample,2,False)
        ensure(first.sign==first.streak==1,'first frame')
        ensure(not q.assess(256,257,sample,2,False).valid,'future image')
        old=q.assess(384,355,sample,2,False)
        ensure(not old.valid,'expired image')
        a=q.assess(512,505,sample,2,False)
        b=q.assess(640,634,sample,2,False)
        ensure(decide([a]*n,2,False)[1]==2 and decide([b]*n,2,False)[1]==3,'pressure restart')
        ensure(decide([test(0,-2)]*n,3,False)[1]==2,'return')
        sample[-1]=-1
        ensure(not q.assess(768,766,sample,2,False).valid,'blackout')
    print('Verified freshness, release, weak receiving end, absent data and voting rules.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--session',nargs='+')
    p.add_argument('--write',action='store_true')
    args=p.parse_args()
    self_test()
    traces,summary=verify_runs(args.session)
    for m,z in summary['methods'].items():
        print(m,z['steps'],'ticks, loans',z['gains'],'receiver checks',z['receiver_confirmed'],
              'minimum room',z['room_min'],z['packet_status'])
    ensure(not args.write or not args.session,'partial result')
    if not args.session:
        results=read(REPORT.parent/'results.json')
        ensure(summary['matrix']==results['matrix'] and set(summary['sessions'])==set(results['sessions']),'matrix')
        for k,v in summary['sessions'].items():ensure(v==results['sessions'][k]['verified'],'cohort')
        for k,z in summary['methods'].items():
            r=results['methods']['All']['methods'][k]
            ensure((z['steps'],z['issued'],z['gains'],z['usable'])==(r['steps'],r['swaps'],r['registered'],r['usable']),'aggregate counter')
        if args.write and not REPORT.exists():
            with REPORT.open('x',encoding='ascii',newline='\n') as f:
                json.dump(summary,f,sort_keys=True,indent=2,allow_nan=False);f.write('\n')
        ensure(summary==read(REPORT),'derived decisions changed')
    print('Reconstructed',summary['steps'],'decisions and',summary['issued'],'lane changes.')


if __name__=='__main__':main()
