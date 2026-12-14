"""Replay one camera at a time. No access to game labels or decision scores."""
from __future__ import annotations
import argparse
import csv
import io
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
REG=HERE.parent
ROOT=REG.parent
WORK=ROOT/'build/regional'
E=HERE/'evidence'
PLACES={'bridge':('looking01','dam01'),'confirm':('sunny01','tornado01'),'curb':('hill01','alpine01')}
sys.path.insert(0,str(REG/'confirm'))
from trial import records,ensure,read,put,digest,encode


def width(area,site):
    path=WORK/PLACES[area][1]/'lanes.csv'
    use=[k for k in records(path) if int(k['segment'])==int(site['segment']) and int(k['passenger'])]
    ensure(len(use)==(4 if area=='bridge' else 2),'unexpected road')
    return max(abs(float(row['lateral']))+float(row['width'])/2 for row in use)


def cameras():
    import optical as op
    import pick
    import numpy as np
    from shadow_camera import FIELDS
    threshold=read(REG/'sight/matrix.json')
    cfg=lambda outer:op.Settings(threshold['high'],threshold['low'],outer=outer)
    signals=io.StringIO(newline='')
    log=csv.writer(signals,lineterminator='\n')
    log.writerow(['clip','frame','time','width',*[s+'_'+k for s in ['orig','memory','mapped'] for k in op.FIELDS]])
    choices={}
    for area,(batch,_) in PLACES.items():
        root=WORK/area/batch
        cache=root/'predictions'
        plan=read(REG/area/'layout.json')
        spec=read(cache/'run.json')
        ensure(spec['model']==threshold['model_sha']==plan['weights'] and spec['device']=='cpu','model')
        pick.SOURCES[area]=batch
        choices[area]={}
        for site in plan['pairs']:
            # Only the first half of the high view contributes to the choice.
            seen,_=pick.scan(area,site['high'],op.Settings(**plan['settings']),True)
            choices[area][site['high']]=dict(trace=seen,rule=pick.choose(seen))
        for site in plan['pairs']:
            span=width(area,site)
            for position in ('high','low'):
                key=site[position]
                file=cache/(key+'.npz')
                mount=root/'corpus/camera'/key/'mount.csv'
                preset=next(item for item in spec['captures'] if item['key']==key)
                ensure(digest(mount)==preset['sha_mount'] and digest(file)==preset['output'],'feed changed')
                frame=records(mount)
                ensure(len(frame)==512 and tuple(frame[0])==FIELDS,'frame schema')
                base,slow,road=[op.Station(cfg(s)) for s in (8.75,8.75,span)]
                base.track=op.Duplicate(cfg(8.75))
                slow.track=op.Replay(base.track)
                from direction import History
                road.track=History(cfg(span))
                with np.load(file,allow_pickle=False) as all_data:
                    times,indices,boxes=[all_data[k] for k in ('times','offsets','boxes')]
                    ensure(len(times)==512 and len(indices)==513 and indices[0]==0 and indices[-1]==len(boxes)
                           and np.all(indices[1:]>=indices[:-1]),'index')
                    for i in range(256,512):
                        row=frame[i]
                        ensure(int(row['frame'])==i and float(row['time'])==times[i],'clock')
                        t=float(times[i]-times[256])
                        packet=op.Packet.from_bytes(op.Packet(i-256,t,op.Camera.at(row)).header())
                        b=boxes[indices[i]:indices[i+1]]
                        readings=[op.PACK.unpack(op.PACK.pack(*s.read(packet,b,True))) for s in (base,slow,road)]
                        log.writerow([key,i,t,span,*[x for reading in readings for x in reading]])
    return choices,signals.getvalue()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true')
    a=p.parse_args()
    selected,data=cameras()
    for city in ('bridge','confirm'):
        ensure(selected[city]==read(REG/'bridge/evidence/siting'/(city+'-choices.json')),'prior high selection')
    ensure(data.count('\n')==4609,'coverage')
    source=E/'feed.csv'
    prefs=E/'placement.json'
    if a.write:
        put(source,data)
        put(prefs,encode(selected))
    ensure(source.read_bytes()==data.encode('ascii') and read(prefs)==selected,'optical replay mismatch')
    print('18 cold starts, 4608 image packets per method, 9 first-half placements',digest(source))
