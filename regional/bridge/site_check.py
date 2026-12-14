"""Score cold-start optical feeds, matched to independent reference events.

Python 3.10+ reconstructs every choice and verifies maximal event counts without
machine-learning software. --compare additionally runs the original assignment
and checks agreement, including all recorded failures.
"""
from __future__ import annotations
from collections import deque
from pathlib import Path
import argparse
import csv
import json
import math
import sys
from typing import NamedTuple

from experiment import HERE,VISION,ROOT,OUT,read,digest,put,ensure

D=OUT/'siting'
REPORT=D/'check.json'
SOURCES={'bridge':'looking01','confirm':'sunny01'}


class Event(NamedTuple):
    sign:int
    start:float
    stop:float
    x:float


def rows(path):
    with path.open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def independent(trace,mount):
    # Independent one-line run calculation for the first half only.
    near=far=0
    history=[]
    warning=None
    for i,(frame,time,lines) in enumerate(trace):
        ensure(frame==i and float(mount[i]['time'])==time and i<256,'decision clock')
        events=[]
        for s,entry in lines:
            ensure(s in (-1,1) and type(entry)==bool,'line pulse')
            events.append((s==1)==entry)
        near+=events.count(True)
        far+=events.count(False)
        if len(set(events))==2:
            history.clear()
        elif events:
            history=[a for a in history if a[1]==events[0] and time-a[0]<1024]
            history.extend((time,k) for k in events)
            if len(history)>=12 and warning is None:
                warning=time
    ensure(len(trace)==256,'incomplete commissioning')
    return dict(near=near,far=far,first=warning,placement='low' if warning is not None else 'high',
                insufficient=warning is None and min(near,far)==0)


def verify(truth,pred,reference):
    # A maximum-cardinality bipartite matching computed with augmenting paths.
    # The published matcher additionally minimizes cost among legal assignments.
    graph=[[j for j,q in enumerate(pred) if p.sign==q.sign and abs(p.x-q.x)<=2.25
            and abs(p.stop-q.stop)<=12] for p in truth]
    used={}
    def extend(i,seen):
        for j in graph[i]:
            if j in seen:continue
            seen.add(j)
            if j not in used or extend(used[j],seen):
                used[j]=i
                return True
        return False
    for i in range(len(truth)):
        extend(i,set())
    if reference:
        links=reference(truth,pred)
        ensure(len(used)==len(links) and all(j in graph[i] for i,j in links.items()),'different event matching')
    return metrics(len(truth),len(pred),len(used))


def metrics(n,p,m):
    return dict(true=n,matched=m,missed=n-m,extra=p-m,precision=m/p if p else None,
                recall=m/n if n else None,f1=2*m/(p+n) if p+n else None)


def pooled(records):
    return metrics(sum(r['true'] for r in records),sum(r['matched']+r['extra'] for r in records),
                   sum(r['matched'] for r in records))


def score(area,reference):
    root=ROOT/'build/regional'/area/SOURCES[area]
    settings=read(ROOT/'regional'/area/'layout.json')
    selected=D/(area+'-choices.json')
    results=D/(area+'-readings.json')
    events=(OUT if area=='bridge' else root/'tables')/'events.csv'
    sensors=read(selected)
    readings=read(results)
    sites={}
    for item in settings['pairs']:
        key=item['high']
        def read_clock(name):
            tab=rows(root/'corpus/camera'/name/'mount.csv')
            ensure([int(a['frame']) for a in tab]==list(range(512)),'record length')
            return tab
        mount=read_clock(key)
        rule=independent(sensors[key]['trace'],mount)
        ensure(rule==sensors[key]['rule'],'different placement')
        site=dict(segment=item['segment'],choice=rule)
        source=None
        for side in ('high','low'):
            name=item[side]
            ensure([r['time'] for r in read_clock(name)]==[r['time'] for r in mount],'clock alignment')
            clips=readings[name]
            start,end=clips['first'],clips['last']
            ensure(start==float(mount[256]['time']) and end==float(mount[511]['time']),'evaluation period')
            observed=[r for r in rows(events) if r['clip']==name and float(r['start'])>=start]
            keys=[tuple(r[k] for k in ('track','sign','start','stop','x')) for r in observed]
            if source is None:source=keys
            ensure(keys==source,'reference journeys')
            truth=[Event(int(k[1]),*map(float,k[2:])) for k in keys]
            pred=[Event(*k) for k in clips['events']]
            ensure(all(a.sign in (-1,1) and start<=a.start<a.stop<=end and math.isfinite(a.x)
                       for a in truth+pred),'event out of bounds')
            site[side]=verify(truth,pred,reference)
        sites[item['id']]=site
    totals={side:pooled([q[side if side!='screen' else q['choice']['placement']] for q in sites.values()])
            for side in ('high','low','screen')}
    return dict(sites=sites,totals=totals,sources={p.name:digest(p) for p in (selected,results,events)})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true')
    p.add_argument('--compare',action='store_true')
    p.add_argument('--area',choices=SOURCES)
    args=p.parse_args()
    original=None
    if args.compare:
        sys.path.insert(0,str(VISION))
        from score import match
        original=match
    result={}
    for area in [args.area] if args.area else SOURCES:
        summary=score(area,original)
        print(area,summary['totals'])
        for k,v in summary['sites'].items():
            print(k,v['choice']['placement'],v['high']['matched'],v['low']['matched'],'of',v['high']['true'])
        result[area]=summary
    result['protocol']=digest(HERE/'selection-plan.md')
    if args.write:
        ensure(args.compare and not args.area,'require complete comparisons')
        put(REPORT,json.dumps(result,sort_keys=True,allow_nan=False,indent=2))
    if not args.area:
        ensure(read(REPORT)==result,'site summary')


if __name__=='__main__':
    main()
