"""Screen native prop origins against all 417 divider poses in the road plane.

An overlap vetoes the proposed layout. A miss cannot approve it. This test
does not measure the width or collision mesh of any street fixture.
"""
import argparse
from collections import Counter
import gzip
import io
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from audit import audit,check,rows,EVID,RUNS,digest,to_json,write_csv
sys.path.insert(0,str(HERE/'plan'))
import alignment

SITES={3:(35778,5620,35006,2739),0:(33685,10430)}
TARGETS=[*SITES[3],*SITES[0]]
RADIUS=.12


def road(site,count):
    source=EVID/'siting/alignment'
    tracking=json.loads((source/'audit.json').read_text())
    if site==3:
        name=tracking['reference']['source']
        path=RUNS/name/'pins.csv'
        check(digest(path)==tracking['reference']['sha256'],'Reference geometry changed')
        data=np.loadtxt(path,delimiter=',',skiprows=1).reshape(417,count+1,5)
        check((data[:,:,0]==np.arange(417)[:,None]).all() and (data[:,:,1]==np.arange(count+1)).all(),'Pin clock')
        return data[:,:,2:]
    check(digest(source/'points.csv')==tracking['files']['points.csv'],'Survey moved')
    obs=[r for r in rows(source/'points.csv') if int(r['site'])==site and r['direction']=='1']
    lines=[]
    for segment in SITES[site]:
        entries=[]
        for donor in ('0','1'):
            r,=[q for q in obs if int(q['segment'])==segment and q['donor']==donor]
            entries.append((r,np.array([[float(r[k+axis]) for axis in 'xyz'] for k in 'pqrs'])))
        lines.append(entries)
    pins=alignment.Survey(alignment.shapes(lines,128)).solve(count)[0]
    anchors=[r for r in rows(source/'exposures.csv') if int(r['site'])==site and
             r['direction']=='1' and int(r['links'])==count]
    check(len(anchors)>=(count+1)*5,'No archived candidate poses')
    for r in anchors:
        xyz=[float(r[k]) for k in 'xyz']
        check(np.linalg.norm(pins[int(r['pose']),int(r['joint'])]-xyz)<.000001,'Candidate changed')
    return pins


def distance(points,position):
    # Point-to-segment distance, including the physical ends of the rail.
    a=points[:,:-1]
    d=points[:,1:]-a
    v=np.array(position)-a
    u=np.clip((v[:,:,0]*d[:,:,0]+v[:,:,2]*d[:,:,2])/(d[:,:,0]**2+d[:,:,2]**2),0,1)
    nearest=a+d*u[:,:,None]
    diff=nearest-position
    dist=np.hypot(diff[:,:,0],diff[:,:,2])
    j,k=np.unravel_index(int(dist.argmin()),dist.shape)
    active=dist.min(1)<=RADIUS
    return dict(nearest_pose=int(j),nearest_link=int(k),gap_m=round(float(dist[j,k])-RADIUS,6),
                grade_difference_m=round(float(diff[j,k,1]),5),poses_inside=int(active.sum()),
                home=int(active[0]),extended=int(active[-1]),during=int(active[1:-1].any()))


def inspect(folder,save):
    root=EVID/'fixtures'/folder.name
    lab=audit(folder)
    log=(folder/'survey.log').read_text(encoding='utf8')
    check('Fixture observers ready count=2' in log and 'Fixture survey finished views=12' in log,'Reader coverage')
    check(lab['mode']=='View' and (folder/'capture.txt').read_text().strip()=='Fixtures','Unexpected mode')
    frames=list(rows(folder/'stations.csv'))
    data=list(rows(folder/'fixtures.csv'))
    check(len(frames)==12 and len({f['paused'] for f in frames})==1 and all(
          int(f['shot'])==i and int(f['segment'])==TARGETS[i%6] and
          (i==0 or int(f['frame'])>int(frames[i-1]['frame'])) for i,f in enumerate(frames)),'Survey coverage')
    for r in data:
        f=frames[int(r['shot'])]
        check(f['segment']==r['segment']==r['focus'] and f['frame']==r['frame'],'Fixture clock')
    def key(r):
        return (int(r['segment']),r['name'],*(round(float(r[k]),3) for k in ('x','y','z')))
    sets=[set(key(r) for r in data if int(r['shot'])//6==direction) for direction in range(2)]
    check(sets[0]|sets[1],'No native render observations')
    print('Sightings',len(data),'unique by direction',list(map(len,sets)),'shared',len(sets[0]&sets[1]))
    print(Counter(v[1] for v in sets[0]|sets[1]))
    proof=[]
    for site,amount in [(3,136),(0,46),(0,48)]:
        pins=road(site,amount)
        if save:
            root.mkdir(parents=True,exist_ok=True)
            if site==3:
                blob=(RUNS/'line05/pins.csv').read_bytes()
            else:
                text=io.StringIO()
                text.write('step,joint,x,y,z\n')
                for step,chain in enumerate(pins):
                    for j,(x,y,z) in enumerate(chain):text.write(f'{step},{j},{x:.10f},{y:.10f},{z:.10f}\n')
                blob=text.getvalue().encode('ascii')
            (root/f'axis-{amount}.csv.gz').write_bytes(gzip.compress(blob,compresslevel=6,mtime=0))
        for target in sorted(sets[0]|sets[1]):
            if target[0] not in SITES[site]:continue
            sample=next(r for r in data if key(r)==target)
            point=[float(sample[k]) for k in 'xyz']
            proof.append(dict(site=site,links=amount,segment=target[0],name=target[1],x=point[0],y=point[1],z=point[2],
                              height_m=sample['metres_h'],lower_radius_m=sample['lower_radius_m'],
                              views=sum(target in group for group in sets),
                              **distance(pins,point)))
        print(site,amount,Counter(v['name'] for v in proof if v['links']==amount and v['poses_inside']))
    if not save:return
    check(set(int(r['segment']) for r in data)==set(TARGETS),'One or more roads unseen')
    for name,records in [('stations',frames),('fixtures',data),('projections',proof)]:
        write_csv(root/(name+'.csv'),list(records[0]),[list(q.values()) for q in records])
    report=dict(run=folder.name,observations=len(data),repeat=len(sets[0]&sets[1]),unique=len(sets[0]|sets[1]),
                radius=RADIUS,poses=417,paused=frames[0]['paused'],raw={name:digest(folder/name)
                for name in ['stations.csv','fixtures.csv']+[f'station-{i}.png' for i in range(12)]},
                files={f.name:digest(f) for f in sorted(root.glob('*.csv*'))})
    to_json(root/'survey.json',report)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('--save',action='store_true')
    args=parser.parse_args()
    check(args.run.isalnum(),'Run ID')
    inspect(RUNS/args.run,args.save)
