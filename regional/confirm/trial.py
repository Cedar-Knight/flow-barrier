"""Prespecified follow-up. No game calls or image access during site selection."""
from pathlib import Path
import csv
import math
import io
import json
import sys
import argparse
HERE=Path(__file__).resolve().parent
REG=HERE.parent
ROOT=REG.parent
sys.path.insert(0,str(REG/'bridge'))
from experiment import overlay,validate,digest,read,put,ensure
WORK=ROOT/'build/regional/confirm'
SURVEY=ROOT/'build/regional/tornado01'
STAGE=WORK/'probe'
CAPTURES=WORK/'captures'
PLAN=HERE/'layout.json'
RANK=HERE/'positions.csv'
OUTPUT=HERE/'evidence'
CITY='Tornado Country'
COLUMNS='segment road lanes value forward reverse slow_f slow_r lights extent x y z dx dy dz inner outer'.split()
SCHEDULE=[(12,0,0),(1,.5,.08),(14,.8,.1)]
PIN=('trial.py','protocol.md','capture.py','judge.py','optical.py','Observe.ps1','test_trial.py',
     '../bridge/experiment.py','../bridge/observe.py','../bridge/assess.py','../bridge/recheck.py',
     '../sight/direction.py','../sight/direction_check.py','../sight/shadow_camera.py','../sight/shadow_check.py',
     '../sight/ballots.py','../sight/matrix.json','../vision/locked.json','../vision/labels.py','../graph/records.py',
     '../probe/Export.cs','../probe/Host.cs','../probe/Network.cs','../probe/Invoke-Probe.ps1')


def records(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def encode(record):
    return json.dumps(record,sort_keys=True,indent=2,ensure_ascii=True,allow_nan=False)


def ranks(folder):
    # Same score and geometry as vision/sites.py. This diagnostic admits
    # 1+1 streets and loads the survey from a separate acquisition directory.
    import numpy as np
    sys.path.insert(0,str(REG/'graph'))
    from records import read_vehicles
    from collections import defaultdict,Counter
    roads={int(q['segment']):q for q in records(folder/'segments.csv')}
    nodes={int(q['node']):q for q in records(folder/'nodes.csv')}
    sites=defaultdict(list)
    for r in records(folder/'lanes.csv'):
        if int(r['passenger']):sites[int(r['segment'])].append(r)
    a=read_vehicles(folder)
    a=a[a['t']<4096]
    ensure(len(a)>0,'empty survey')
    code=a['segment'].astype(np.int64)*256+a['slot']
    visits=np.unique(code*2**32+a['identity'])
    volume=Counter((visits//2**32).tolist())
    delay=Counter(code[a['v100']<10].tolist())
    output=[]
    for seg,group in sites.items():
        r=roads[seg]
        if len(group) not in (2,4,6) or int(r['restricted']) or 'Tunnel' in r['road']:continue
        a,b=int(r['a']),int(r['b'])
        def point(row,field=''):return np.array([float(row[field+c]) for c in 'xyz'])
        vector=point(nodes[b])-point(nodes[a])
        n=np.linalg.norm(vector)
        if n<58 or abs(vector[1])>.07*n:continue
        if min(point(r,'a')@vector,-point(r,'b')@vector)/n<.995:continue
        direct=np.array([1 if int(l['a'])==a else -1 for l in group])
        if sum(direct)!=0:continue
        seq=np.array([[point(t,c) for c in ('pqrs' if sign==1 else 'srqp')] for t,sign in zip(group,direct)])
        origin=seq[:,0].mean(0)
        along=seq[:,-1].mean(0)-origin
        length=np.linalg.norm(along)
        if length<46:continue
        along/=length
        right=np.cross([0,1,0],along)
        right/=np.linalg.norm(right)
        gap=(seq[:,0]-origin)@right
        if not np.all(gap*direct>0):continue
        def sides(count):
            return [sum(count[seg*256+int(row['slot'])] for row,s in zip(group,direct) if s==d) for d in (1,-1)]
        flow=sides(volume)
        if not sum(flow):continue
        slow=sides(delay)
        signal=int(nodes[b]['lights'])
        score=2*min(flow)+.6*sum(flow)+min(sum(slow)/60,15)+2*signal
        output.append([seg,r['road'],len(group),round(score,2),*flow,*slow,signal,round(float(length),2),
            *[round(float(k),6) for k in np.r_[origin,along]],round(float(min(abs(gap))),2),round(float(max(abs(gap))),2)])
    return sorted(output,key=lambda k:(-k[3],k[0]))


def render_positions(folder):
    raw=io.StringIO(newline='')
    out=csv.writer(raw,lineterminator='\n')
    out.writerow(COLUMNS)
    out.writerows(ranks(folder))
    return raw.getvalue()


def design(source):
    old=read(REG/'bridge/layout.json')
    items=[]
    batch=[CITY]
    table=records(RANK)
    ensure(len(table)>=3 and len({t['segment'] for t in table})==len(table),'too few sites')
    for row in table:
        a,b,l,r,s=[int(row[k]) for k in ('forward','reverse','slow_f','slow_r','lights')]
        value=round(2*min(a,b)+.6*(a+b)+min((l+r)/60,15)+2*s,2)
        ensure(a+b>0 and value==float(row['value']),'ranking invalid')
    ensure(table==sorted(table,key=lambda r:(-float(r['value']),int(r['segment']))),'site order')
    for i,(r,(hour,rain,fog)) in enumerate(zip(table,SCHEDULE),1):
        label=f'new{i}'
        angle=round(24+math.degrees(math.atan(5.5/25)-math.atan(9/25)),6)
        def view(tag,h,pitch):
            data=[label+tag,r['segment'],512,4,*[r[k] for k in ('x','y','z','dx','dy','dz')],
                  h,pitch,45,0,0,hour,rain,fog]
            return ','.join(map(str,data))
        high,low=view('High',9,24),view('Low',5.5,angle)
        batch.extend([low,high] if i==2 else [high,low])
        items.append(dict(id=label,segment=int(r['segment']),high=label+'High',low=label+'Low',
                         height=9,pitch=24,lower=5.5,tilt=angle,hour=hour,rain=rain,fog=fog))
    return dict(survey=source,positions=digest(RANK),protocol={p:digest(HERE/p) for p in PIN},
              city=CITY,batch=batch,pairs=items,images=3072,artifact=old['artifact'],device=old['device'],
              settings=old['settings'],threads=old['threads'],weights=old['weights'])


def locked():
    cfg=read(PLAN)
    ensure(cfg==design(cfg['survey']),'follow-up drift')
    return cfg


def stage():
    validate()
    data=locked()
    for rel,body in overlay().items():
        put(STAGE/rel,body)
        ensure(digest(STAGE/rel)==data['artifact'][rel],'instrument changed')
    put(STAGE/'plan.txt','\n'.join(data['batch']))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--select',action='store_true')
    p.add_argument('--check',action='store_true')
    args=p.parse_args()
    if args.select:
        ensure((SURVEY/'survey.txt').read_text(encoding='ascii').splitlines()==[CITY,'4096'],'wrong survey')
        s=(SURVEY/'survey.log').read_text(encoding='utf8')
        ensure('COMPLETE tick=4096 ' in s and 'Exit dedicated survey' in s and 'ERROR' not in s,'incomplete survey')
        ensure(not list(CAPTURES.glob('*/capture.log')),'images already taken')
        data=render_positions(SURVEY)
        put(RANK,data)
        source={f:digest(SURVEY/f) for f in
               ('survey.log','survey.txt','segments.csv','lanes.csv','nodes.csv','cars.bin','versions.csv')}
        put(PLAN,encode(design(source)))
        print(len(records(RANK)),'eligible segments')
    if not args.check:stage()
    print(digest(PLAN),*locked()['batch'],sep='\n')
