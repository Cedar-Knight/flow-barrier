"""Entry cohorts across two survey lines on a straight road. Offline only.

Every estimate is a duration in simulation ticks. Each crossing is bracketed
by adjacent eight-tick samples. Track the same vehicle lifetime for the whole
passage. A lane change on this street is allowed, missing data is not.
"""
import argparse
from collections import Counter,defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path
import statistics
import numpy as np
from prove import RUNS,EVID,rows,rows_out,to_json,check,read_vehicles,safety,digest
from windows import periods,match

@dataclass(frozen=True)
class Point:
    tick:int
    identity:int
    vehicle:int
    segment:int
    station:float
    lateral:float
    near_stop:bool

def route(folder):
    road=list(rows(folder/'strip.csv'))
    segs,ids,*_=(folder/'street.txt').read_text().splitlines()
    chain=tuple(map(int,segs.split()))
    ids=list(map(int,ids.split()))
    check(chain==tuple(int(r['segment']) for r in road) and len(chain)+1==len(ids),'Road chain')
    nodes={int(r['node']):np.array([float(r[k]) for k in 'xz']) for r in rows(folder/'nodes.csv')}
    ref=nodes[ids[0]]
    axis=nodes[ids[-1]]-ref
    axis/=np.linalg.norm(axis)
    normal=np.array([-axis[1],axis[0]])
    check(max(abs((nodes[n]-ref)@normal) for n in ids)<.25,'Only straight corridors are supported')
    places=[(nodes[n]-ref)@axis for n in ids]
    check(min(np.diff(places))>20,'Repeated or inverted junction')
    corners=[np.array([float(r[k+c]) for c in 'xz']) for r in road for k in 'ab']
    limits=[(p-ref)@axis for p in corners]
    length=float(max(limits)-min(limits))
    check(abs(length-sum(float(r['length']) for r in road))<.5,'Interrupted centreline')
    return chain,ref+axis*min(limits),axis,length

def tracks(folder):
    chain,origin,axis,length=route(folder)
    cars=read_vehicles(folder)
    selected=cars[np.isin(cars['segment'],chain)]
    points=defaultdict(list)
    for c in selected:
        dx=float(c['x10'])/10-origin[0];dz=float(c['z10'])/10-origin[1]
        p=Point(int(c['t']),int(c['identity']),int(c['vehicle']),int(c['segment']),
            float(dx*axis[0]+dz*axis[1]),float(dz*axis[0]-dx*axis[1]),bool(c['v100']<10))
        points[p.identity].append(p)
    return chain,length,points

def actual_tick(a,b,low,high,cut):
    check(b-a==8 and low<cut<=high,'Unbracketed crossing')
    return a+8*(cut-low)/(high-low)

def passages(track,chain,length,pad,last_tick,sign):
    check(sign in (1,-1) and length>2*pad>0,'Invalid survey')
    orient=lambda p:p.station if sign==1 else length-p.station
    valid=lambda p:abs(p.lateral)<=9.5
    expected=chain if sign==1 else chain[::-1]
    for first,(a,b) in enumerate(zip(track,track[1:])):
        check(a.identity==b.identity and a.vehicle==b.vehicle and b.tick>a.tick,'Lifetime swap or broken time order')
        if not (b.tick-a.tick==8 and valid(a) and valid(b) and orient(a)<pad<=orient(b)):continue
        start=actual_tick(a.tick,b.tick,orient(a),orient(b),pad)
        status='horizon' if track[-1].tick==last_tick else 'track_end'
        segments=[a.segment]
        observed=0
        exit_t=None;at=a.tick;stopped=0
        for j in range(first+1,len(track)):
            previous,current=track[j-1],track[j]
            if current.tick-previous.tick!=8:status='gap';break
            if not valid(current):status='left_road';break
            low,high=orient(previous),orient(current)
            if high<low-1:status='reversal';break
            if high-low>48:status='jump';break
            if current.segment!=segments[-1]:segments.append(current.segment)
            observed+=1;at=current.tick
            stopped+=int(current.near_stop)
            if low<length-pad<=high:
                if tuple(segments)!=expected:status='incomplete_chain';break
                exit_t=actual_tick(previous.tick,current.tick,low,high,length-pad)
                status='passed';break
        yield dict(identity=a.identity,vehicle=a.vehicle,pad=pad,
            direction='priority' if sign==1 else 'opposite',entry_tick=round(start,4),
            last_sample=at,status=status,exit_tick=round(exit_t,4) if exit_t is not None else None,
            duration=round(exit_t-start,4) if exit_t is not None else None,
            distance_m=round(length-2*pad,3),observed_steps=observed,near_stop_steps=stopped,
            segments=' '.join(map(str,segments)))

def measure(folder,spans):
    chain,length,bodies=tracks(folder)
    records=[];stats=[]
    horizon=spans[-1][2]
    for pad in [24,16,32]:
        for direction,sign in [('priority',1),('opposite',-1)]:
            group=[]
            for body in bodies.values():
                for item in passages(body,chain,length,pad,horizon,sign):
                    row=dict(run=folder.name,**item)
                    group.append(row)
                    records.append(row)
            for phase,left,right in spans:
                entered=[r for r in group if left<r['entry_tick']<=right]
                values=[r['duration'] for r in entered if r['status']=='passed']
                states=Counter(r['status'] for r in entered)
                check(len(entered)==sum(states.values()),'Lost entry')
                stats.append(dict(run=folder.name,pad=pad,metres=round(length-2*pad,3),direction=direction,
                    phase=phase,lo=left,hi=right,entries=len(entered),completed=len(values),
                    exit_by_phase_end=sum(r['exit_tick'] is not None and r['exit_tick']<=right for r in entered),
                    exits=sum(r['exit_tick'] is not None and left<r['exit_tick']<=right for r in group),
                    unconfirmed=len(entered)-len(values),
                    horizon=states['horizon'],stopped_tracking=states['track_end'],gap=states['gap'],
                    path_change=sum(states[k] for k in ('left_road','reversal','jump','incomplete_chain')),
                    median_ticks=round(statistics.median(values),2) if values else None,
                    mean_ticks=round(statistics.mean(values),2) if values else None,
                    p90_ticks=round(float(np.quantile(values,.9)),2) if values else None))
    return records,stats

def analyse(action,control,out,diagnostic=False,*,evidence=EVID):
    match(action,control)
    proof=json.loads((evidence/'street'/action.name/'verification.json').read_text())
    passed=proof['mechanism_verified']
    check(passed or diagnostic,'Use --diagnostic for a failed run with a complete phase ledger')
    config=safety(action)
    check(config['opened'] and config['restored'] and json.loads(json.dumps(config))==proof['guard'],'Incomplete or changed clock')
    spans=periods(config)
    all_cars=[];all_groups=[]
    for folder in (control,action):
        audit=json.loads((evidence/'street'/folder.name/'audit.json').read_text())
        for filename in ('street.txt','nodes.csv','strip.csv','cars.bin'):
            check(digest(folder/filename)==audit['files'][filename],'Raw timing input changed')
        cars,groups=measure(folder,spans)
        all_cars+=cars;all_groups+=groups
        for r in groups:
            if r['phase'] in ('loan','all') and r['pad']==24:
                print(*(r[k] for k in ('run','phase','direction','entries','completed','median_ticks','p90_ticks','unconfirmed')))
    rows_out(out/'passages.csv',all_cars)
    rows_out(out/'travel.csv',all_groups)
    to_json(out/'timing.json',dict(unit='simulation tick',cadence=8,main_inset_m=24,sensitivity_insets_m=[16,32],
        mechanism_verified=passed,diagnostic_only=not passed,
        cohort='Observed entry during window (lo, hi]. Completion by end of run. Exit counts are by exit time.',
        scope='Straight road between two internal lines. Includes all assigned lanes. Excludes approach and junction waits.',
        limits='Durations use linear interpolation of completed passages. Each endpoint is bracketed to eight ticks. Missing continuity never counts as completion.'))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('trial');p.add_argument('control')
    p.add_argument('--diagnostic',action='store_true',help='Keep times from completed exchanges that failed another check')
    arg=p.parse_args()
    check(arg.trial.isalnum() and arg.control.isalnum(),'Labels')
    analyse(RUNS/arg.trial,RUNS/arg.control,EVID/'street'/(arg.trial+'-'+arg.control),arg.diagnostic)
