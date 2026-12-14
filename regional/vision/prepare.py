"""Pack only the declared training and tuning cities. Never enumerate test frames."""
import argparse
import csv
import gzip
import hashlib
import json
import numpy as np
import cv2
from frames import Feed
from optics import W,H
from labels import inventory,WORK,identifiers,raw
from records import check,to_json,digest


WIDTH,HEIGHT,STRIDE=384,224,4
M,N=WIDTH//STRIDE,HEIGHT//STRIDE
MAX_OBJECTS=56
TARGET='x0 y0 x1 y1 px py role fz focus'.split()
SCHEMA=2


def body_rows(path):
    with gzip.open(path,'rt',encoding='utf8') as stream:
        yield from csv.DictReader(stream)


def audit_root(corpus,key):
    origins=[]
    for note in sorted((corpus/'audit').glob('*.json')):
        audit=json.loads(note.read_text(encoding='utf8'))
        if key in audit.get('sealed',[]):origins.append(note.stem)
    if len(origins)!=1:raise ValueError('Expected one sealed origin for '+key)
    return origins[0]


def pack(corpus,out,key,meta):
    check(meta['split'] in ('train','dev'),'No holdouts in the training process')
    check(meta['key']==key,'Key')
    score=corpus/'score'/key
    mount=corpus/'camera'/key
    summary=json.loads((score/'summary.json').read_text(encoding='utf8'))
    n=int(summary['frames'])
    check(n==meta['count'] and digest(score/'bodies.csv.gz')==summary['files']['bodies.csv.gz'],'Label hash')
    p=out/key;note=p/'index.json'
    source=audit_root(corpus,key)
    if note.exists():
        ref=json.loads(note.read_text(encoding='ascii'))
        check(ref['summary']==digest(score/'summary.json') and ref['schema']==SCHEMA and
              all(digest(p/k)==h for k,h in ref['files'].items()),'Cache changed, use a new location')
        return ref
    p.mkdir(exist_ok=False,parents=True)
    feed=Feed(mount)
    check(len(feed)==n,'Frame count')
    ids=raw(WORK/source/key,'id',n)
    images=np.lib.format.open_memmap(p/'images.npy',mode='w+',dtype=np.uint8,shape=(n,HEIGHT,WIDTH,3))
    seg=np.empty((n,N,M),np.uint8)
    rgb=hashlib.sha256()
    for i in range(n):
        tick,image=feed[i]
        rgb.update(feed.raw[i])
        cv2.resize(image,(WIDTH,HEIGHT),dst=images[i],interpolation=cv2.INTER_AREA)
        mask=(identifiers(ids[i],215)>0).astype(np.uint8)*255
        cv2.resize(mask[::-1],(M,N),dst=seg[i],interpolation=cv2.INTER_AREA)
    images.flush();del images
    check(rgb.hexdigest()==summary['sha_rgb'],'RGB digest')
    targets=np.zeros((n,MAX_OBJECTS,len(TARGET)),np.float32)
    count=np.zeros(n,np.int32)
    for r in body_rows(score/'bodies.csv.gz'):
        if r['keep']!='1':continue
        i=int(r['frame']);k=count[i]
        check(k<MAX_OBJECTS,'Capacity')
        targets[i,k,:8]=[float(r[name]) for name in TARGET[:-1]]
        targets[i,k,8]=float(r['eligible'])
        count[i]+=1
    check(int(count.sum())==summary['accepted'],'Rejected or skipped annotation')
    np.save(p/'targets.npy',targets,allow_pickle=False)
    np.save(p/'seg.npy',seg,allow_pickle=False)
    ref=dict(key=key,source=source,schema=SCHEMA,split=meta['split'],n=n,accepted=int(count.sum()),
             max_targets=int(count.max()),summary=digest(score/'summary.json'),
             files={f.name:digest(f) for f in sorted(p.glob('*.npy'))})
    to_json(note,ref)
    return ref


def select(split,keys=None):
    if split not in ('train','dev'):raise ValueError('Forbidden split')
    index=inventory()
    seq=[k for k,v in index.items() if v['split']==split and (keys is None or k in keys)]
    if not seq or keys is not None and set(keys)!=set(seq):raise ValueError('Wrong split')
    return [(k,index[k]) for k in seq]


if __name__=='__main__':
    cv2.setNumThreads(1)
    cli=argparse.ArgumentParser()
    cli.add_argument('split',choices=('train','dev'))
    cli.add_argument('keys',nargs='*')
    args=cli.parse_args()
    for name,info in select(args.split,args.keys or None):
        obj=pack(WORK/'corpus',WORK/'pack',name,info)
        print(name,obj['n'],obj['accepted'],obj['max_targets'],flush=True)
