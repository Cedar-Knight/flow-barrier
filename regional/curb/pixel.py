"""Two independent image observers. Neither branch reads labels or game state."""
from __future__ import annotations
import argparse
import csv
import io
import sys
from pathlib import Path
import numpy as np
from plan_road import AREA,BASE,OUT,REG,PLAN,LAST,read,ensure,digest,put,widths
sys.path.insert(0,str(REG/'sight'))
from shadow_camera import Packet,Camera,Station,Settings,TRIAL_LIMIT,PACK,FIELDS
from optical import FIELDS as MEASURES


def observe(where,name,settings,bands):
    root=BASE/where/name
    run=root/'predictions/run.json'
    sources=read(run)
    ensure(sources['model']==settings['weights'] and sources['kind']=='lens','different detector')
    text=io.StringIO(newline='')
    tab=csv.writer(text,lineterminator='\n')
    tab.writerow(['clip','frame','time']+[kind+'_'+k for kind in ('base','road') for k in MEASURES])
    ensure({p['key'] for p in sources['captures']}==set(bands),'wrong clips')
    for meta in sources['captures']:
        key=meta['key']
        optics=root/'corpus/camera'/key/'mount.csv'
        model=root/'predictions'/(key+'.npz')
        ensure(digest(optics)==meta['sha_mount'] and digest(model)==meta['output'],'sensor data')
        stations=[Station(Settings(**dict(settings['settings'],outer=radius))) for radius in (TRIAL_LIMIT,bands[key])]
        with optics.open(encoding='ascii') as f,np.load(model,allow_pickle=False) as p:
            rows=csv.DictReader(f)
            times,offsets,boxes=p['times'],p['offsets'],p['boxes']
            ensure(len(times)==512 and tuple(rows.fieldnames)==FIELDS and len(offsets)==513 and offsets[0]==0
                   and offsets[-1]==len(boxes) and min(np.diff(offsets))>=0,'instrument schema')
            for i,(t,r) in enumerate(zip(times,rows,strict=True)):
                ensure(i==int(r['frame']) and float(r['time'])==t,'clock error')
                pkt=Packet.from_bytes(Packet(i,float(t),Camera.at(r)).header())
                data=boxes[offsets[i]:offsets[i+1]]
                a,b=[PACK.unpack(PACK.pack(*s.read(pkt,data,True))) for s in stations]
                tab.writerow([key,i,t,*a,*b])
    return text.getvalue()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('area',choices=['confirm','curb'])
    p.add_argument('--write',action='store_true')
    p.add_argument('--name')
    a=p.parse_args()
    if a.area=='confirm':
        layout=read(REG/'confirm/layout.json')
        bands=widths(LAST,layout['pairs'])
        name='sunny01'
    else:
        layout=read(PLAN)
        bands=layout['bands']['curb']
        name=a.name or 'hill01'
    ensure(name.isalnum(),'identifier')
    signal=observe(a.area,name,layout,bands)
    path=OUT/(a.area+'-camera.csv')
    if a.write:put(path,signal)
    ensure(signal.encode('ascii')==path.read_bytes(),'observer drift')
    print(a.area,bands,signal.count('\n')-1,'packet pairs')
