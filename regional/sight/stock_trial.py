"""Materialize estimates before opening any evaluator file.

No render truth, native vehicle position, road result or previous trip is read.
Use stock_check.py separately after this command finishes.
"""
from __future__ import annotations
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path
from io import StringIO
import argparse
import csv
import json
from stock import Segment,Sample,WINDOW,FIELDS

HERE=Path(__file__).resolve().parent
DATA=HERE.parents[1]/'build/regional/sight'
MATRIX=HERE/'matrix.json'
STATIONS=('w','e','m1','m2','m3')
DEST=HERE/'inventory'
NAMES=['session','round','method','profile','poll','direction','quality','shutter',
       'incoming','outgoing','signed',*FIELDS]


def plan(until):
    matrix=json.loads(MATRIX.read_text(encoding='utf-8'))
    return [job for job in matrix['jobs'] if job['index']<=until and job['design']!='counters']


def paths(until):
    folder=DEST if until==5 else DATA/'stock-preview'/str(until)
    return folder/'forecasts.csv',folder/'check.json'


def signals(home):
    channels=defaultdict(list)
    with (home/'optical.csv').open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            seq=channels[int(r['round']),int(r['site'])]
            if int(r['frame'])!=len(seq):raise ValueError('Non-contiguous station clock')
            seq.append(Sample(float(r['t']),tuple(int(r['pairs_'+k]) for k in ('f','b')),
                   tuple(float(r['stock_'+k]) for k in ('f','b')),float(r['model_ms'])>=0
                   and float(r['valid'])>=104 and float(r['gap'])<=21))
    return channels


def deadlines(path,n):
    with (path/'votes.csv').open(encoding='utf-8-sig',newline='') as f:
        for record in csv.DictReader(f):
            t=int(record['t'])
            if 0<t<5376:
                yield t,tuple(float(record[k+'_at']) if record[k+'_at'] else None for k in STATIONS[:n])


def run(feeds,limits):
    road=Segment(len(feeds))
    clocks=[[x.time for x in stream] for stream in feeds]
    for step,(t,caps) in enumerate(limits,1):
        if t!=WINDOW*step:raise ValueError('Poll clock')
        packets=[]
        for site,stream,clock,cut in zip(road.sites,feeds,clocks,caps,strict=True):
            if cut is None:
                packets.append(None)
                continue
            hi=bisect_right(clock,cut)
            if not hi or clock[hi-1]!=cut or cut>t or hi<len(site.times):raise ValueError('Delivery bound')
            packets.append(stream[len(site.times):hi])
        at,status,states=road.poll(t,packets)
        for d in (0,1):
            result=dict(poll=t,direction=d,shutter=at,quality=status)
            if states:result.update(states[d])
            yield result


def compute(until):
    target=StringIO(newline='')
    writer=csv.DictWriter(target,NAMES,lineterminator='\n')
    writer.writeheader()
    samples=0
    for job in plan(until):
        base=DATA/job['name']
        feeds=signals(base)
        for num,case in enumerate(job['cases'],1):
            n=case['size']
            if n==1:continue
            home=base/f"run-{num:02d}-{case['profile']}"
            group=[feeds[num,j] for j in range(n)]
            if not all(group):raise ValueError('Missing feed')
            for sample in run(group,deadlines(home,n)):
                writer.writerow(dict(session=job['name'],round=num,method=case['method'],
                                     profile=case['profile'],**sample))
                samples+=1
    if samples!=until*6*41*2:raise ValueError('Missing polls')
    return target.getvalue().encode('ascii')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--until',type=int,choices=range(1,6),default=5)
    p.add_argument('--write',action='store_true')
    opts=p.parse_args()
    path=paths(opts.until)[0]
    forecast=compute(opts.until)
    if opts.write and not path.exists():
        path.parent.mkdir(exist_ok=True,parents=True)
        with path.open('xb') as f:f.write(forecast)
    if path.read_bytes()!=forecast:raise ValueError('Different estimator output')
    print('Checked',forecast.count(b'\n')-1,'directional predictions before evaluation')


if __name__=='__main__':main()
