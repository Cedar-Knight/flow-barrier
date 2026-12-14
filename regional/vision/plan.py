"""Freeze city splits and optical test conditions before acquiring labelled data."""
import csv
from pathlib import Path
import hashlib
import json
from sites import CITIES

BASE=Path(__file__).resolve().parent
BATCHES=BASE/'plans'
# Rank is one-based from the independent count survey. No labelled image or
# future control response participates in this order.
SCHEDULE={
    'fix':('train',[(1,0),(4,1),(2,2),(7,3),(3,4),(5,5),(4,6),(9,1),(1,7)]),
    'ferry':('train',[(1,0),(2,1),(3,2),(4,3),(5,4),(8,5),(1,6),(7,7)]),
    'garden':('dev',[(1,0),(3,2),(2,3),(4,5),(1,6)]),
    'crew':('test',[(1,0),(3,2),(2,3),(4,5),(1,6)]),
    'dam':('test',[(1,0),(3,2),(2,3),(4,5),(1,6)])
}
# Height, downward pitch, vertical angle of view, start and end rail offset,
# requested local game hour, rain and fog. Engine readings are logged separately.
VIEWS=[
    (8.5,23,43,0,0,12,0,0),
    (10,26,45,0,0,10,.1,0),
    (9,24,43,0,3,13,.8,.1),
    (10,25,45,0,0,22,0,0),
    (11,28,46,-2.5,0,8,.2,.15),
    (8.5,23,43,0,0,16,.45,.075),
    (9,25,45,0,0,2,.6,.05),
    (9.5,24,43,1.8,-1.2,11,0,0)
]


def plan(city,split,entries):
    stations=list(csv.DictReader((BASE/'sites'/(city+'.csv')).open(encoding='utf8')))
    out=[CITIES[city]]
    header='key,segment,count,interval,x,y,z,dx,dy,dz,height,pitch,fov,offset0,offset1,hour,rain,fog'.split(',')
    manifest=[]
    for j,(rank,opt) in enumerate(entries):
        r=stations[rank-1]
        key=f'{city}{j+1:02}'
        count=704 if split=='train' else 896
        line=[key,r['segment'],count,4]+[r[k] for k in ['x','y','z','dx','dy','dz']]+list(VIEWS[opt])
        out.append(','.join(map(str,line)))
        manifest.append(dict(city=city,split=split,rank=rank,view=opt,lanes=int(r['lanes']),
                             extent=float(r['extent']),outer=float(r['outer']),inner=float(r['inner']),
                             **dict(zip(header,line))))
    file=BATCHES/(city+'.txt')
    file.write_text('\n'.join(out)+'\n',encoding='ascii',newline='\n')
    return manifest


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__=='__main__':
    BATCHES.mkdir(exist_ok=True)
    all_seqs=[]
    for name,(split,entries) in SCHEDULE.items():all_seqs.extend(plan(name,split,entries))
    files=sorted((BASE/'game').glob('*.cs'))+sorted(BATCHES.glob('*.txt'))+[
        BASE/'plan.py',BASE/'sites.py',BASE/'capture.ps1']
    pack=dict(sequences=all_seqs,files={p.relative_to(BASE).as_posix():digest(p) for p in files})
    (BATCHES/'manifest.json').write_text(json.dumps(pack,indent=2)+'\n',encoding='ascii',newline='\n')
    print(len(all_seqs),'sessions',sum(r['count'] for r in all_seqs),'camera frames')
