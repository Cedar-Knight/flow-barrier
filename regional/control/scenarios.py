"""Generate paired, exogenous disturbances once. No controller is imported here."""
from pathlib import Path
import argparse
import csv
import hashlib
import json
import random

from corridor import HERE
from records import write_csv,check,to_json,digest

# Programmed times and rates are synthetic. Arrival counts are fixed within each interval
# while individual departure slots are randomized. All policies consume the same input file.
NAMES=('balanced','commute','evening','festival','egress','incident','works','rain','signal','compound')
END=1140
CENTER=240
PEAK_END=780
SITE_WINDOW=15
DEV=tuple(range(101,105))
HOLD=tuple(range(1901,1913))
FIELDS='case scenario seed plan start end onset until location capacity_pct speed_pct signal_cut sensor_drop branch_ratio heavy_ratio demand_sha count route_sha site_order'
# Arrival intensity in vehicles per second of model time. The entry stream is finite.
RATES={
    'balanced':(.39,.39,.11), 'commute':(.94,.097,.098),'evening':(.92,.092,.09),
    'festival':(.84,.24,.30),'egress':(1.39,.11,.19),'incident':(.91,.095,.10),
    'works':(.89,.18,.12),'rain':(.86,.12,.13),'signal':(.89,.14,.14),'compound':(1.,.15,.24)
}


def make(city,folder,kind,seed,layout):
    code=NAMES.index(kind)
    base=seed*1999+code*7919
    rng=random.Random(base)
    plan=-1 if kind in ('evening','egress') else 1
    start=CENTER+rng.randint(-108,116)
    duration=rng.randint(435,604)
    if kind=='egress':duration=rng.randint(215,285)
    if kind=='festival':start+=65
    end=start+duration
    n=len(layout['path'])
    loc=rng.randrange(layout['join'],n)
    if kind=='signal':loc=layout['join']-1
    onset=start+rng.randint(26,151)
    until=min(end+100,onset+rng.randint(120,300))
    cap=speed=100
    cut=drop=0
    if kind=='incident':
        cap=rng.choice([0,20,31])
        speed=rng.randint(25,54)
    elif kind=='works':
        cap=rng.randint(34,58); speed=rng.randint(40,77)
        onset=max(0,start-rng.randrange(140))
        until=end+rng.randint(16,114)
    elif kind=='rain':
        cap=rng.randint(68,88); speed=rng.randint(45,68)
        until=min(END,end+rng.randrange(140))
    elif kind=='signal':
        cut=rng.randint(48,82)
    elif kind=='compound':
        cap=rng.randint(17,40);speed=rng.randint(31,59)
        cut=rng.randint(23,53);drop=rng.choice([2,3,4])
    else:
        onset,until=-1,-1
    volumes=list(RATES[kind])
    volumes[0]*=rng.uniform(.92,1.10)
    volumes[1]*=rng.uniform(.85,1.15)
    volumes[2]*=rng.uniform(.82,1.2)
    rates=volumes[:] if plan>0 else [volumes[1],volumes[0],volumes[2]]
    trips=[]
    for stream in range(3):
        gen=random.Random(1597*base+stream)
        for start_t,end_t,rate in ((0,start,[.23,.21,.082][stream]),(start,end,rates[stream]),
                                     (end,END,[.21,.22,.073][stream])):
            count=round((end_t-start_t)*rate)
            for _ in range(count):
                t=gen.randrange(start_t,end_t)
                trips.append((t,stream))
    # Each observed road fragment is replayed once, placed independently in the synthetic clock.
    background=random.Random(seed*13331)
    trips.extend((background.randrange(END),i+3) for i in range(layout['ambient']))
    trips.sort()
    order=list(range(len(layout['order'])))
    random.Random(seed*104729+code*101).shuffle(order)
    name=kind+'-'+str(seed)
    data=''.join(f'{t},{path}\n' for t,path in trips).encode('ascii')
    h=hashlib.sha256(data).hexdigest()
    (folder/(name+'.txt')).write_bytes(data)
    return (name,kind,seed,plan,start,end,onset,until,loc,cap,speed,cut,drop,
            round(volumes[2],5),round(volumes[0],5),h,len(trips),layout['files']['routes.csv'],' '.join(map(str,order)))


def build(source,out,names,seeds,scenarios=NAMES):
    check(not out.exists(),'Use a fresh event folder')
    for name in names:
        panel=out/name
        panel.mkdir(parents=True)
        geometry=json.loads((source/name/'layout.json').read_text(encoding='utf8'))
        check(geometry['files']['routes.csv']==digest(source/name/'routes.csv'),'Route inventory changed')
        write_csv(panel/'cases.csv',FIELDS,(make(name,panel,k,s,geometry) for k in scenarios for s in seeds))
        print(name,len(seeds)*len(scenarios),digest(panel/'cases.csv'))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=Path)
    ap.add_argument('--inputs',type=Path,default=HERE/'inputs')
    ap.add_argument('--protocol',choices=('dev','test'),default='dev')
    a=ap.parse_args()
    test=a.protocol=='test'
    build(a.inputs,a.output,('fix','ferry','garden','crew','dam') if test else ('fix',),HOLD if test else DEV)
