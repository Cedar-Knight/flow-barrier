"""Replay the 2-D point-against-divider check from recorded joint coordinates."""
import csv
import gzip
from hashlib import sha256
from io import StringIO
import json
from math import hypot,dist
from pathlib import Path

SITES={0:(33685,10430),3:(35778,5620,35006,2739)}


def check(yes,message):
    if not yes:raise ValueError(message)


def table(p):
    return list(csv.DictReader(p.read_text(encoding='utf-8-sig').splitlines()))


def read(p):
    return json.loads(p.read_text())


def lookup(row):
    return (int(row['segment']),row['name'],*(round(float(row[k]),3) for k in 'xyz'))


def nearest(x,z,a,b):
    dx=b[0]-a[0]
    dz=b[2]-a[2]
    u=max(0.,min(1.,((x-a[0])*dx+(z-a[2])*dz)/(dx*dx+dz*dz)))
    return hypot(x-a[0]-u*dx,z-a[2]-u*dz)


def series(pins,r):
    x,z=float(r['x']),float(r['z'])
    return [min(nearest(x,z,a,b) for a,b in zip(line,line[1:])) for line in pins]


def grid(root,base,n):
    raw=gzip.decompress((root/f'axis-{n}.csv.gz').read_bytes())
    if n==136:
        received=sha256(raw).hexdigest()
        check(received==read(base/'siting/alignment/audit.json')['reference']['sha256'],'Native pin reference')
        for p in (base/'street').glob('*/rail.json'):
            r=read(p)
            if not r.get('verified') or r['geometry']['shift_m']!=6:continue
            if read(p.parent/'account.json').get('rail_profile')=='bow-v4':continue
            if table(p.parent/'strip.csv')[0]['slot']=='7':
                check(r['files']['pins.csv']==received,'Inconsistent on-road geometry')
    pins=[[] for _ in range(417)]
    for row in csv.DictReader(StringIO(raw.decode('utf-8-sig'))):
        chain=pins[int(row['step'])]
        check(int(row['joint'])==len(chain),'Joint sequence')
        chain.append(tuple(float(row[k]) for k in 'xyz'))
    for line in pins:
        check(len(line)==n+1 and all(abs(dist(a,b)-2)<.0004 for a,b in zip(line,line[1:])),'Link count or length')
    site=3 if n==136 else 0
    anchors=[r for r in table(base/'siting/alignment/exposures.csv') if int(r['site'])==site and
             r['direction']=='1' and int(r['links'])==n]
    check(len(anchors)>=(n+1)*5,'No joint reference')
    for q in anchors:
        at=pins[int(q['pose'])][int(q['joint'])]
        check(dist(at,[float(q[k]) for k in 'xyz'])<(.002 if n==136 else .000001),'Reference mismatch')
    return pins

def verify(base):
    for summary in sorted((base/'fixtures').glob('*/survey.json')):
        s=read(summary)
        root=summary.parent
        sites=SITES[3]+SITES[0]
        files={'fixtures.csv','stations.csv','projections.csv','axis-136.csv.gz','axis-46.csv.gz','axis-48.csv.gz'}
        check(s['poses']==417 and s['radius']==.12 and set(s['files'])==files and
              all(sha256((root/k).read_bytes()).hexdigest()==h for k,h in s['files'].items()),'Survey inputs')
        snap=table(root/'stations.csv')
        observed=table(root/'fixtures.csv')
        check(len(snap)==12 and all(q['paused']==s['paused'] and int(q['shot'])==i and int(q['segment'])==sites[i%6]
              for i,q in enumerate(snap)) and s['observations']==len(observed),'Viewpoints')
        check(all(snap[int(q['shot'])]['frame']==q['frame'] and q['segment']==q['focus']==snap[int(q['shot'])]['segment']
              for q in observed),'Render association')
        seen=[set(lookup(q) for q in observed if int(q['shot'])//6==i) for i in range(2)]
        union=seen[0]|seen[1]
        check({key[0] for key in union}==set(sites) and s['repeat']==len(seen[0]&seen[1]) and
              len(union)==s['unique'],'Missing origin')
        proof=table(root/'projections.csv')
        count=0
        for n,site in ((136,3),(46,0),(48,0)):
            pins=grid(root,base,n)
            subset=[r for r in proof if int(r['links'])==n]
            expected={key for key in union if key[0] in SITES[site]}
            check(expected=={lookup(v) for v in subset} and len(subset)==len(expected),'Missing fixtures')
            count+=len(subset)
            for r in subset:
                v=next(q for q in observed if lookup(q)==lookup(r))
                check(int(r['views'])==sum(lookup(r) in z for z in seen) and int(r['site'])==site and
                      all(float(r[k])==float(v[k]) for k in 'xyz') and r['height_m']==v['metres_h'],'Prop identity')
                distances=series(pins,r)
                inside=[q<=.12 for q in distances]
                best=min(distances)
                j,k=int(r['nearest_pose']),int(r['nearest_link'])
                gap=nearest(float(r['x']),float(r['z']),pins[j][k],pins[j][k+1])
                check(abs(best-.12-float(r['gap_m']))<.0000011 and abs(gap-best)<.0000011,'Planar distance')
                check([int(r[q]) for q in ('home','extended','during','poses_inside')]==
                      [inside[0],inside[-1],any(inside[1:-1]),sum(inside)],'Prop intersection')
            print('Fixture screen  ',site,n,'links',sum(int(v['poses_inside'])>0 for v in subset),'of',len(subset),
                  'observed origins inside 2-D envelope')
        check(count==len(proof),'Unverified projections')


if __name__=='__main__':verify(Path(__file__).resolve().parents[1]/'evidence')
