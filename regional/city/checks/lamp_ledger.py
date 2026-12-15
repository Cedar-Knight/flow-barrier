"""Independent horizontal checks for the lamp bypass. Standard library only."""
import csv
import gzip
from hashlib import sha256
import io
from math import cos,dist,hypot,pi,sqrt
from pathlib import Path

import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from band import gauge
from fixture_ledger import check,lookup,nearest,read,series,table,SITES


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def controls(root):
    key=read(root/'gate.json')
    check(key['radius_m']==.30 and key['minimum_m']==.05 and
          set(key['files'])=={'predictions.csv','fitting.csv','lamp-gate.csv'} and
          all(sha(root/n)==h for n,h in key['files'].items()),'Survey gate changed')
    ref=table(root/'fixture01/fixtures.csv')
    def lights(rows):
        return sorted((int(r['shot']),lookup(r),r['scale'],r['metres_h'],r['yaw']) for r in rows
                      if r['name']=='Avenue Light')
    source=lights(ref)
    check(len(source)==24 and all(float(q[2])==1 for q in source),'Unknown lamp type')
    tests=sorted((root/'metrology').glob('*/summary.json'))
    check([q.parent.name for q in tests]==['fixture02','fixture03','fixture04'],'Missing calibration attempt')
    passed=[]
    for p in tests:
        info=read(p)
        check(p.parent.name==info['run'] and set(info['files'])=={'fixtures.csv','stations.csv','light-base.csv'},
              'Lamp log provenance')
        for name,h in info['files'].items():
            data=p.parent/name
            check(sha(data)==h and sha256(data.read_bytes().replace(b'\n',b'\r\n')).hexdigest()==info['raw'][name],
                  'Survey bytes differ from raw recording')
        marks=table(p.parent/'stations.csv')
        seen=table(p.parent/'fixtures.csv')
        check(len(marks)==12 and len({f['paused'] for f in marks})==1 and
              all(int(q['shot'])==n and int(q['segment'])==(SITES[3]+SITES[0])[n%6] and
                  (n==0 or int(q['frame'])>int(marks[n-1]['frame'])) for n,q in enumerate(marks)) and
              all((q['frame'],q['segment'])==(marks[int(q['shot'])]['frame'],marks[int(q['shot'])]['segment'])
                  for q in seen) and lights(seen)==source,'Mismatched fixture sets')
        problem=''
        try:value=gauge(table(p.parent/'light-base.csv'))
        except ValueError as exc:
            value=None
            problem=str(exc)
        check(info['exclusion']==problem and info['result']==value,'Altered measurement')
        if value:
            check(0<value['radius_m']<=key['radius_m'],'Lamp base exceeds test radius')
            passed.append(p.parent.name)
    check(passed==[key['source']],'Incorrect reference')
    lamps=table(root/'lamp-gate.csv')
    expected=sorted((r for r in ref if int(r['shot'])<4 and r['name']=='Avenue Light'),key=lambda r:float(r['x']))
    check(len(lamps)==len(expected)==8 and
          all(float(row['radius_m'])==.30 and all(row[k]==r[k] for k in ('segment','x','y','z'))
              for row,r in zip(lamps,expected)),'Unexpected lamp coordinates')
    return lamps


def pose(step):
    def blend(w):
        u=min(1.,max(0.,w))
        return u**3*(10-15*u+6*u*u)
    def joint(n):
        h=.3*(1-cos(pi*n/10.5))
        s=1-abs(n)/68
        v=step/416
        amount=.92*blend((v-.585*s*(1+s-s*s))/.415)+.08*blend(v)
        return h+(6-h)*amount
    z=[joint(n) for n in range(-68,69)]
    x=[0.]
    for a,b in zip(z[68:],z[69:]):
        x.append(x[-1]+sqrt(4-(b-a)**2))
    return list(zip([-k for k in x[:0:-1]]+x,z))


def history(root):
    old=table(root/'home.csv')
    fit=table(root/'fitting.csv')
    check(len(old)==56 and len(fit)==4 and {f['run'] for f in fit}=={'line04','line05','railF1','railF2'},
          'Missing home positions')
    pinned=pose(0)
    count=0
    for f in fit:
        comparison=[a for a in old if a['run']==f['run']]
        check(len({r['offset_cm'] for r in comparison})==14 and all(a['boxes']==f['boxes'] for a in comparison),
              'Stationary coverage')
        for r in comparison:
            g=abs(float(r['z'])-float(r['offset_cm'])/100)-float(r['dz'])-.12
            check(abs(g-float(r['gap_m']))<1e-6 and (g<=0)==(int(r['contacts'])>0),'Flat witness')
        x,z,dx,dz=map(float,[f[k] for k in ['x','z','dx','dz']])
        inside=[v[1] for a,b in zip(pinned,pinned[1:]) if a[0]<=x+dx+.12 and b[0]>=x-dx-.12 for v in (a,b)]
        value=max(min(inside)-z,z-max(inside))-dz-.12
        check(abs(value-float(f['gap_m']))<1e-6 and value>0 and int(f['contacts'])==0,'Home witness')
        count+=int(f['boxes'])
    print('Lamp survey     2 rejected controls, 1 calibrated. Four archived minima from',count,'home samples')


def check_run(root,lamps,trial):
    saved=root/'bypass'/trial.name
    log=read(saved/'result.json')
    check(log['trial']==trial.name and log['gate']==sha(root/'lamp-gate.csv') and
          sha(saved/'lamp-check.csv')==log['checks'] and
          sha256((saved/'lamp-check.csv').read_bytes().replace(b'\n',b'\r\n')).hexdigest()==log['raw'],'Logged gate')
    pin_bytes=gzip.decompress((saved/'pins.csv.gz').read_bytes())
    rail=next((read(trial/name) for name in ('rail.json','partial_rail.json','cancelled_rail.json')
               if (trial/name).is_file()),None)
    check(sha256(pin_bytes).hexdigest()==log['pins'] and rail and
          rail.get('files',{}).get('pins.csv',log['pins'])==log['pins'],'Wrong pin set')
    pins=[[] for _ in range(417)]
    for r in csv.DictReader(io.StringIO(pin_bytes.decode('utf-8-sig'))):
        j=int(r['step'])
        check(0<=j<=416 and int(r['joint'])==len(pins[j]),'Joint order')
        pins[j].append(tuple(float(r[k]) for k in 'xyz'))
    cx,_,cz=pins[0][68]
    check(abs(cx+574.9891)<.001 and abs(cz+320.3123)<.001,'Unknown axis')
    for j,points in enumerate(pins):
        check(len(points)==137 and all(abs(x-cx-u)<.00025 and abs(z-cz-v)<.00025 and abs(y-286)<2
                 for (x,y,z),(u,v) in zip(points,pose(j))) and
              all(abs(dist(a,b)-2)<.001 for a,b in zip(points,points[1:])),'Bow geometry')
    movement=max(hypot(a[0]-b[0],a[2]-b[2]) for p,q in zip(pins,pins[1:]) for a,b in zip(p,q))
    check(movement<.09,'Joint speed')
    predictions=table(root/'predictions.csv')
    actual=table(saved/'lamp-check.csv')
    check(len(lamps)==len(actual)==len(predictions),'Gate size')
    gaps=[]
    for lamp,a,b in zip(lamps,actual,predictions):
        check(all(lamp[k]==a[k]==b[k] for k in ('segment','x','z')),'Wrong lamp')
        gap=min(series(pins,lamp))-.42
        f,k=int(a['step']),int(a['joint'])
        check(0<=f<=416 and 0<=k<136 and
              abs(nearest(float(a['x']),float(a['z']),pins[f][k],pins[f][k+1])-.42-gap)<.0002 and
              abs(gap-float(a['gap_m']))<.0002 and abs(gap-float(b['gap_m']))<.0004 and gap>.05,
              'Lamp gap or prediction mismatch')
        gaps.append(gap)
    check(abs(min(gaps)-log['min_gap_m'])<.0002,'Published minimum')
    print(trial.name,'lamp check',len(gaps),'bases x 417 poses. Planar gap',round(min(gaps),4),'m')


def verify(base):
    root=base/'fixtures'
    lamps=controls(root)
    history(root)
    for p in sorted((base/'street').glob('*/account.json')):
        if read(p)['rail_profile']=='bow-v4':check_run(root,lamps,p.parent)


if __name__=='__main__':verify(Path(__file__).resolve().parents[1]/'evidence')
