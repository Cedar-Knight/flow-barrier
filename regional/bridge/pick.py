"""Replay a high-only site check and independent, cold-start trackers.

No game reference, masks, actor IDs or observation scores can enter this file.
"""
from __future__ import annotations
import argparse
import csv
import json
import sys
from pathlib import Path
from itertools import islice
import numpy as np
from experiment import VISION,ROOT,OUT,digest,read,ensure,put

sys.path.insert(0,str(VISION))
from frames import Packet,FIELDS
from optics import Camera
from line_watch import Watch,LIMIT
from tracking import Monitor,Settings

SPLIT=256
D=OUT/'siting'
SOURCES={'bridge':'looking01','confirm':'sunny01'}


def scan(area,key,settings,first):
    root=ROOT/'build/regional'/area/SOURCES[area]
    base=root/'predictions'
    mount=root/'corpus/camera'/key/'mount.csv'
    src=base/(key+'.npz')
    record=next(v for v in read(base/'run.json')['captures'] if v['key']==key)
    ensure(digest(mount)==record['sha_mount'] and digest(src)==record['output'],'feed integrity')
    start,stop=(0,SPLIT) if first else (SPLIT,2*SPLIT)
    tracker=Monitor(settings)
    timeline=[]
    pairs=[]
    with mount.open(encoding='ascii') as f,np.load(src,allow_pickle=False) as matrix:
        data=csv.DictReader(f)
        ensure(tuple(data.fieldnames)==FIELDS and record['frames']==2*SPLIT,'sensor schema')
        ticks,beg,boxes=[matrix[v] for v in ('times','offsets','boxes')]
        for i,r in enumerate(islice(data,start,stop),start):
            t=float(r['time'])
            ensure(int(r['frame'])==i and ticks[i]==t,'clock')
            packet=Packet.from_bytes(Packet(i,t,Camera.at(r)).header())
            val=tracker.sample(packet,boxes[beg[i]:beg[i+1]])
            timeline.append([i,t,[[int(a.sign),bool(a.entry)] for a in val.lines]])
            pairs.extend([int(e.sign),float(e.start),float(e.stop),float(e.x)] for e in val.pairs)
        ensure(len(timeline)==SPLIT,'short feed')
    return timeline,pairs


def choose(timeline):
    from line_watch import Pulse
    screen=Watch()
    for _,time,lines in timeline:
        screen.push(time,[Pulse(*a) for a in lines])
    warning=screen.first.get(LIMIT)
    return dict(placement='low' if warning else 'high',near=screen.totals[0],far=screen.totals[1],
                insufficient=not warning and min(screen.totals)==0,first=warning[0] if warning else None)


def run(area,write):
    plan=read(VISION.parent/area/'layout.json')
    cfg=Settings(**plan['settings'])
    def save(label,value):
        path=D/(area+'-'+label+'.json')
        if write:
            put(path,json.dumps(value,sort_keys=True,allow_nan=False,separators=(',',':')))
        ensure(read(path)==value,'changed '+label)
    decisions={}
    for spec in plan['pairs']:
        times,_=scan(area,spec['high'],cfg,True)
        decisions[spec['high']]=dict(trace=times,rule=choose(times))
        print(spec['high'],decisions[spec['high']]['rule'],flush=True)
    save('choices',decisions)
    outputs={}
    for spec in plan['pairs']:
        for which in ('high','low'):
            key=spec[which]
            times,pred=scan(area,key,cfg,False)
            outputs[key]=dict(first=times[0][1],last=times[-1][1],events=pred)
    save('readings',outputs)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('area',choices=SOURCES)
    p.add_argument('--write',action='store_true')
    a=p.parse_args()
    run(a.area,a.write)
