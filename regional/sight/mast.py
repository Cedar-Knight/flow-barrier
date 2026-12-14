"""Check the extrinsic offset recorded in each live camera packet.

Match by lateral position to the fixed joint trajectory, independently from
the interpolated exposure timestamp. A discrepancy from a clock-only pose
is descriptive. It is not an image localization error or an accuracy claim.
"""
from __future__ import annotations
import argparse
from bisect import bisect_left
from collections import defaultdict
from functools import lru_cache
import json
from math import floor,isfinite
from pathlib import Path
from statistics import median
from replicate import HERE,DATA,read,rows,fingerprint,ensure,ints
from road import joints,SAMPLES
from ballots import POSITIONS

PLAN=HERE/'matrix.json'
OUTPUT=HERE/'evidence/mast.json'
EDGE=.005


@lru_cache(None)
def path(section):
    # Cameras look eastward. A centre 25 m ahead is between the two gates.
    x=section-25
    curve=[]
    for i in range(SAMPLES+1):
        q=joints(i)
        j=bisect_left([e[0] for e in q],x)
        (a,z),(b,w)=q[j-1:j+1]
        ensure(a<=x<=b,'camera outside barrier')
        curve.append(z+(x-a)/(b-a)*(w-z))
    ensure(max(curve)==5 and min(curve)==0 and all(a<b for a,b in zip(curve,curve[1:])),'ambiguous reversal')
    return tuple(curve)


def examine(sample,position,moves):
    total=len(sample)
    ensure(total>0,'no camera frames')
    curve=path(position)
    diagnostics=[];drift=[];residual=[]
    covered=defaultdict(list)
    # Assign a packet to the nearest transfer interval only to set its sign
    # and identify pre/post dwell. Do not fit a clock correction.
    for t,z in sample:
        ensure(isfinite(t) and isfinite(z) and abs(z)<=5.000001,'unexpected offset')
        if not moves:
            ensure(z==0,'motion without transfer')
            continue
        m=min(moves,key=lambda u:abs(t-(u[3]+u[4])/2))
        a,b,start,clear,flip,last=m
        progress=(z-5*(a-2))/(b-a)
        j=bisect_left(curve,progress)
        frame=min((max(0,j-1),min(SAMPLES,j)),key=lambda i:abs(progress-curve[i]))
        dist=abs(curve[frame]-progress)
        residual.append(dist)
        ensure(dist<.000002,'offset not on calibrated profile')
        expected=min(SAMPLES,max(0,floor(t-clear+.5)))
        drift.append(abs(curve[expected]-progress))
        if EDGE<progress<5-EDGE:
            # Avoid the two flat tails, where several poses round alike.
            ensure(all(abs(curve[k]-progress)>2e-6 for k in (frame-1,frame+1)),'ambiguous discrete step')
            delta=clear+frame-t
            covered[start].append((frame,t,delta))
            diagnostics.append((delta,abs(curve[expected]-progress)))
    for a,b,start,clear,flip,opened in moves:
        interval=covered[start]
        ensure(interval and all(u[0]<v[0] and u[1]<v[1] for u,v in zip(interval,interval[1:])),'repeated or reversed step')
        plateau=[z for t,z in sample if opened<=t and t<min([x[2] for x in moves if x[2]>start]+[sample[-1][0]+1])]
        ensure(plateau and max(abs(z-5*(b-2)) for z in plateau)<1e-6,'wrong final position')
    summary=dict(frames=total,at=position,x=position-25,transfers=len(moves),
                 interior=len(diagnostics),max_offset_error=max(residual,default=0),
                 clock_discrepancy_m=max(drift,default=0),samples_per_motion=[len(r) for r in covered.values()])
    return summary,diagnostics


def describe(items):
    if not items:return None
    def profile(seq):
        seq=sorted(seq)
        return dict(low=seq[0],median=median(seq),p95=seq[(95*len(seq)+99)//100-1],high=seq[-1])
    return dict(n=len(items),exposure_difference_ticks=profile([x[0] for x in items]),
                clock_discrepancy_m=profile([x[1] for x in items]))


def collect(n):
    plan=read(PLAN)
    logged={}
    viewed={};total=[]
    for job in plan['jobs']:
        if job['index']>n or job['design']=='counters':continue
        base=DATA/job['name']
        obj=read(base/'verified.json')[base.name]
        logged[base.name]=fingerprint(base/'verified.json')
        ensure(fingerprint(base/'optical.csv')==obj['optical'],'exposures changed')
        local=defaultdict(list)
        for v in rows(base/'optical.csv'):
            num,i,k=ints(v,'round site frame')
            stack=local[num,i]
            ensure(k==len(stack) and (not stack or float(v['t'])>stack[-1][0]),'camera time')
            # Local right points toward decreasing world Z.
            stack.append((float(v['t']),-float(v['offset'])))
        for num,(r,c) in enumerate(zip(obj['rounds'],job['cases'],strict=True),1):
            positions=POSITIONS[:r['sites']] if r['sites']>1 else [18*(r['slot']-2)]
            packet_count=0
            for i,q in enumerate(positions):
                data,motion=examine(local.pop((num,i)),q,r['loans'])
                label=f'{base.name}/{num}/{i}'
                viewed[label]=dict(**data,method=c['method'],profile=c['profile'],moving=describe(motion))
                total.extend(motion)
                packet_count+=data['frames']
            ensure(packet_count==r['valid_rgb']==r['packets'],'different exposure count')
        ensure(not local,'unknown camera')
    ensure(len(viewed)==27*n,'site count')
    overall=dict(streams=len(viewed),frames=sum(v['frames'] for v in viewed.values()),
                 shifts_at_sites=sum(v['transfers'] for v in viewed.values()),
                 moving=describe(total),max_error_m=max(v['max_offset_error'] for v in viewed.values()),
                 max_clock_difference_m=max(v['clock_discrepancy_m'] for v in viewed.values()))
    return dict(sessions=logged,matrix=fingerprint(PLAN),interior_margin_m=EDGE,streams=viewed,summary=overall,
              code={p:fingerprint(HERE/p) for p in ('mast.py','road.py','src/MedianView.cs','src/CameraStand.cs')})


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--until',type=int,choices=range(1,6),default=5)
    cli.add_argument('--write',action='store_true')
    args=cli.parse_args()
    check=collect(args.until)
    print(check['summary'])
    if args.until!=5:
        ensure(not args.write,'partial checks stay local');return
    official=read(HERE/'evidence/results.json')
    ensure(all(official['sessions'][k]['verified']==a for k,a in check['sessions'].items()),'different recordings')
    ensure(check['summary']['frames']==sum(v['valid'] for v in official['latency'].values()),'official frame total')
    if args.write and not OUTPUT.exists():
        with OUTPUT.open('x',encoding='utf8',newline='\n') as f:
            json.dump(check,f,sort_keys=True,indent=2,allow_nan=False);f.write('\n')
    ensure(read(OUTPUT)==check,'different calibration record')


if __name__=='__main__':main()
