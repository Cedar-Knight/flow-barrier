"""Training-only quarantine for vehicle render lag, before any augmentation."""
from collections import Counter,defaultdict
import argparse
from pathlib import Path
import json
import numpy as np
from labels import identifiers,raw
from records import check,digest,rows,to_json,write_csv
from prepare import WORK,body_rows,audit_root,select

HERE=Path(__file__).resolve()
RADIUS=23  # adjacent proof exposures are 24 images apart


def investigate(key,dest):
    base=WORK/'corpus'
    root=WORK/audit_root(base,key)/key
    folder=base/'score'/key
    info=json.loads((folder/'summary.json').read_text())
    idx=WORK/'pack'/key/'index.json'
    check(json.loads(idx.read_text())['split']=='train','Never quarantine a validation or test frame')
    # Ignore a few changed pixels at the edge of another moving car. Keep
    # low-contrast headlights and shadows separate from invisible overlays.
    images=raw(root,'rgb',info['frames'])
    masks=raw(root,'id',info['frames'])
    proof=raw(root,'checks',info['proof_frames'])
    candidates=defaultdict(list)
    n_proofs=0
    for i,r in enumerate(rows(root/'frames.csv')):
        j=int(r['proof'])
        if j<0:continue
        n_proofs+=1
        obj=identifiers(masks[i],215)
        any_delta=np.any(images[i]!=proof[j],axis=2)
        size=np.bincount(obj.ravel(),minlength=216)
        active=np.bincount(obj[any_delta],minlength=216)
        for k in np.flatnonzero((size>=66)&(10*active<size)):
            if k>0:candidates[i].append((int(k),int(active[k]),int(size[k])))
    check(n_proofs==info['proof_frames'],'Proof count')
    obs=[];possible=[];expanded=defaultdict(list)
    for v in body_rows(folder/'bodies.csv.gz'):
        i=int(v['frame']);k=int(v['slot']);track=int(v['track'])
        if int(v['pixels'])>0:possible.append((i,track))
        for which,changed,size in candidates.get(i,()):
            if k==which:
                check(int(v['pixels'])==size,'Proof silhouette changed')
                expanded[track].append(i)
                obs.append((i,track,k,v['role'],size,changed,v['keep']))
    avoid=sorted({i for i,track in possible if any(abs(i-w)<=RADIUS for w in expanded.get(track,()))})
    dest.mkdir(parents=True,exist_ok=False)
    write_csv(dest/'proof.csv','frame track slot role area changed keep',obs)
    data=dict(key=key,n=info['frames'],index=digest(idx),method=digest(HERE),proof=digest(dest/'proof.csv'),
              windows=obs,exclude=avoid,rad=RADIUS)
    to_json(dest/'log.json',data)
    print(key,'suspects',len(obs),'excluded',len(avoid),flush=True)
    return data


def read(key):
    path=WORK/'quarantine'/key
    data=json.loads((path/'log.json').read_text())
    check(data['key']==key and data['index']==digest(WORK/'pack'/key/'index.json') and
          data['proof']==digest(path/'proof.csv') and data['method']==digest(HERE),'Quarantine changed')
    return data


def selected(archive,step):
    mask=[];summary={}
    for k,ref in archive.sources.items():
        data=read(k)
        check(data['index']==ref,'Quarantine training set changed')
        avoid=set(data['exclude'])
        mask.extend(i not in avoid for i in range(0,data['n'],step))
        summary[k]=dict(excluded=len(avoid),digest=digest(WORK/'quarantine'/k/'log.json'))
    check(len(mask)==len(archive) and any(mask),'Empty or incomplete archive')
    return np.flatnonzero(mask),summary


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--extra',nargs='*')
    p.add_argument('--extra-only',action='store_true')
    args=p.parse_args()
    keys=[] if args.extra_only else [key for key,_ in select('train')]
    if args.extra:
        from enrich import training_clips
        keys.extend(key for key,_ in training_clips(args.extra))
    total=missing=0
    for key in keys:
        dest=WORK/'quarantine'/key
        result=read(key) if dest.exists() else investigate(key,dest)
        total+=result['n'];missing+=len(result['exclude'])
    print('Quarantine',missing,'of',total,'remaining',total-missing)
