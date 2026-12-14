"""Target supplemental freight and low-light sequences on the two training maps."""
import argparse
import json
from collections import Counter
import numpy as np
from prepare import WORK,pack,audit_root
from plan import BASE
from sites import CITIES,ROOT
from records import digest,read_vehicles,rows,write_csv,check,to_json

# Site rank in the pre-image road inventory. Select from the earlier non-image
# survey by observed truck counts, not future images or evaluation scenes.
CLIPS={
    'cargo':('fix',[
        (8,False,9.,24.,45.,0.,0.,22.,.05,.015),
        (5,False,9.5,24.,44.,0.,3.,12.,.5,.035),
        (22,True,9.,25.,45.,0.,0.,2.,.45,.05),
        (4,False,9.,24.,45.,0.,0.,13.,0.,0.)]),
    'haul':('ferry',[
        (14,False,10.,25.,45.,0.,0.,22.,0.,0.),
        (25,True,8.5,23.,43.,0.,0.,12.,0.,0.),
        (15,False,9.,25.,45.,0.,0.,2.,.6,.05),
        (28,True,9.,24.,43.,0.,3.,13.,.8,.1)])
}
COUNT=832
HERE=BASE/'freight'


def ranking(city,stations):
    folder=ROOT/'data'/city
    fleet={r['id']:r['name'] for r in rows(folder/'fleet.csv')}
    lookup={int(r['identity']):fleet[r['model']] for r in rows(folder/'life.csv') if r['kind']=='enter'}
    records=read_vehicles(folder)
    aggregate={}
    for k,s in enumerate(stations,1):
        m=records[(records['segment']==int(s['segment']))&(records['t']<8192)]
        counts=Counter(lookup[v] for v in np.unique(m['identity']))
        truck=sum(v for name,v in counts.items() if name.startswith(('Ore Truck','Oil Truck','Tractor','Forestry Truck')))
        aggregate[k]=[s['segment'],sum(counts.values()),truck,sum(v for x,v in counts.items() if x.startswith('Forestry Truck'))]
    return aggregate


def prepare():
    HERE.mkdir(exist_ok=True)
    lines=[]
    for prefix,(city,views) in CLIPS.items():
        if city not in ('fix','ferry'):raise ValueError('Never enhance using test or tuning data')
        sites=list(rows(BASE/'sites'/(city+'.csv')))
        counts=ranking(city,sites)
        write_csv(HERE/(city+'.csv'),'site segment total freight timber',[[k]+v for k,v in counts.items()])
        data=[CITIES[city]]
        for j,(rank,back,*camera) in enumerate(views,1):
            r=sites[rank-1]
            key=prefix+str(j).zfill(2)
            xyz=np.array([float(r[t]) for t in ['x','y','z']])
            direction=np.array([float(r[t]) for t in ['dx','dy','dz']])
            if back:
                xyz+=float(r['extent'])*direction
                direction*=-1
            values=[key,r['segment'],COUNT,4,*np.round(xyz,6),*direction,*camera]
            row=','.join(map(str,values))
            data.append(row)
            lines.append(dict(city=city,key=key,split='train',count=COUNT,line=row,rank=rank,reversed=back,
                              session=prefix,survey_freight=counts[rank][2]))
        (HERE/(prefix+'.txt')).write_text('\n'.join(data)+'\n',encoding='ascii',newline='\n')
    to_json(HERE/'plan.json',dict(source=digest(BASE/'plans/manifest.json'),clips=lines,
          evidence=digest(WORK/'evaluation/nano-garden/metrics.json'),
          files={p.name:digest(p) for p in sorted(HERE.iterdir()) if p.suffix in ('.txt','.csv')}))


def training_clips(prefixes):
    base=json.loads((HERE/'plan.json').read_text(encoding='utf8'))
    check(base['source']==digest(BASE/'plans/manifest.json') and
          all(digest(HERE/f)==h for f,h in base['files'].items()),'Changed freight plan')
    check(set(prefixes)<=set(CLIPS),'Unknown training pack')
    clips=[]
    for q in base['clips']:
        if q['session'] not in prefixes:continue
        key=q['key'];city=q['city']
        check(q['split']=='train' and city in ('fix','ferry') and key not in ('fix','ferry'),'No crossing the holdout')
        source=audit_root(WORK/'corpus',key)
        actual=(WORK/source/'batch.txt').read_text(encoding='ascii').splitlines()
        expected=(HERE/(q['session']+'.txt')).read_text(encoding='ascii').splitlines()
        check(actual==expected and actual[0]==CITIES[city] and q['line'] in expected[1:],'Wrong camera origin')
        clips.append((key,q))
    return clips


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('stage',choices=['plan','pack'])
    ap.add_argument('prefixes',nargs='*')
    args=ap.parse_args()
    if args.stage=='plan':prepare()
    else:
        for k,meta in training_clips(args.prefixes or list(CLIPS)):
            r=pack(WORK/'corpus',WORK/'pack',k,meta)
            print(k,r['accepted'],flush=True)
