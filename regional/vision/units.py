"""Optional training-only experiment. One visible box per truck combination."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import numpy as np
from prepare import WORK,MAX_OBJECTS,TARGET,body_rows
from records import check,digest,to_json
from optics import W,H


def joined(folder):
    """Merge the visible pixels only. A hidden cab never becomes a positive box.

    Require an accepted member of the combination. Supervise one group box
    from the observed portion and regress the lead ground reference from it.
    Parked cars remain possible positives in their own role.
    """
    n=json.loads((folder/'summary.json').read_text())['frames']
    by_frame=[{} for _ in range(n)]
    stats=Counter()
    for pose,body in zip(body_rows(folder/'poses.csv.gz'),body_rows(folder/'bodies.csv.gz'),strict=True):
        check((pose['frame'],pose['track'])==(body['frame'],body['track']),'Body order')
        team=by_frame[int(body['frame'])]
        v=int(pose['vehicle'])*(-1 if body['role']=='2' else 1)
        check(v not in team,'Reused body in one frame')
        team[v]=(body,int(pose['leader']))
    out=np.zeros((n,MAX_OBJECTS,len(TARGET)),np.float32)
    for i,team in enumerate(by_frame):
        groups=defaultdict(list)
        for vid,(row,head) in team.items():
            key=vid
            for k in range(32):
                previous=team[key][1]
                if previous==0 or previous not in team:break
                key=previous
            else:raise ValueError('Trailer cycle')
            groups[key].append(row)
        j=0
        for vid,members in groups.items():
            lead=team[vid][0]
            used=[r for r in members if r['keep']=='1']
            if not used:continue
            stats['bodies']+=len(used)
            if len(members)==1 or lead['role']!='0':
                for v in used:
                    out[i,j]=[float(v[name]) for name in TARGET[:-1]]+[float(v['eligible'])]
                    j+=1
                continue
            front_x=float(lead['px']);front_y=float(lead['py'])
            # The target centre must be in the picture. Preserve standalone
            # roles when a truck is mostly off the edge of the sensor.
            if not (0<=front_x<W and 0<=front_y<H and 1<float(lead['z'])<95):
                for v in used:
                    out[i,j]=[float(v[name]) for name in TARGET[:-1]]+[float(v['eligible'])]
                    j+=1
                continue
            visible=[v for v in members if int(v['pixels'])>=12]
            region=[min(float(v[k]) for v in visible) for k in ('x0','y0')]
            region.extend(max(float(v[k]) for v in visible) for k in ('x1','y1'))
            out[i,j]=region+[front_x,front_y,0,float(lead['fz']),float(lead['eligible'])]
            stats['linked_units']+=1
            stats['cab_below_threshold']+=int(lead['keep']!='1')
            j+=1
        stats['targets']+=j
    return out,dict(stats)


def change_targets(archive,step):
    total=Counter();notes={}
    for key,expected in archive.sources.items():
        p=WORK/'pack'/key
        ref=json.loads((p/'index.json').read_text())
        check(ref['split']=='train' and expected==digest(p/'index.json'),'No validation target edits')
        folder=WORK/'corpus'/'score'/key
        cache=WORK/'joined'/key
        meta=cache/'summary.json'
        if not meta.exists():
            joined_array,stats=joined(folder)
            cache.mkdir(exist_ok=False,parents=True)
            np.save(cache/'units.npy',joined_array,allow_pickle=False)
            to_json(meta,dict(stats=stats,sha=digest(cache/'units.npy'),setup=expected,code=digest(Path(__file__))))
        row=json.loads(meta.read_text())
        check(row['setup']==expected and row['sha']==digest(cache/'units.npy') and row['code']==digest(Path(__file__)),'Cached units changed')
        q=np.load(cache/'units.npy',allow_pickle=False)[::step]
        check(not q[:,archive.capacity:].any(),'Capacity')
        archive.targets[archive.keys==key]=q[:,:archive.capacity]
        total.update(row['stats']);notes[key]=digest(meta)
    return dict(notes=notes,total=dict(total))
