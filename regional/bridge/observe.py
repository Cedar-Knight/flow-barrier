"""Seal the paired camera feeds, then run the frozen pixel-only process."""
from __future__ import annotations
import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
from experiment import VISION,ROOT,STAGE,WORK,RUNROOT,LOCK,read,digest,ensure,validate

sys.path.insert(0,str(VISION))
from labels import (inventory,annotate,make_feed,rows,write_csv,to_json,inspect_log,cv2,Feed)
from freeze import verify_locked

IDENTITY='frame slot vehicle track model x y z rx ry rz ux uy uz fx fy fz flags leader parked'.split()
CLOCK='frame unity reference timer offset fov draws proof'.split()


def match(a,b,attrs):
    hits=0
    stamp=sha256()
    for x,y in zip(rows(a),rows(b),strict=True):
        left=[x[k] for k in attrs]
        ensure(left==[y[k] for k in attrs],'paired render drift at '+a.name+' '+str(hits))
        stamp.update((','.join(left)+'\n').encode('ascii'))
        hits+=1
    return dict(length=hits,sha256=stamp.hexdigest())


def seal(path,config):
    root=RUNROOT/path
    out=WORK/path/'corpus'
    versions={x['Name']:x['SHA256'].lower() for x in rows(root/'versions.csv')}
    for key,sha in config['artifact'].items():
        f=STAGE/key
        ensure(sha==digest(f),'staged file changed')
        if key.endswith('.cs'):ensure(versions[f.name]==sha,'source mismatch')
    actual=(root/'batch.txt').read_text(encoding='ascii').splitlines()
    ensure(actual==config['batch'],'capture plan')
    capture=(root/'capture.log').read_text(encoding='utf8')
    ensure('COMPLETE sessions=6' in capture and 'Exit dedicated study' in capture and
           'ERROR' not in capture and 'INTERRUPTED' not in capture,'probe not complete')
    diags=list(inspect_log(root))
    ensure(not any(list(diags[0][1].values())[:5]),'game error')
    old=inventory()
    verify_locked()
    expected=[r.split(',')[0] for r in actual[1:]]
    ensure(len(set(expected))==len(expected) and set(expected).isdisjoint(old),'original corpus')
    cv2.setNumThreads(1)
    snapshot={}
    for pair in config['pairs']:
        a,b=[root/pair[k] for k in ('high','low')]
        key=pair['id']
        check=match(a/'frames.csv',b/'frames.csv',CLOCK)
        ensure(check['length']==config['images']//6,'incomplete pair')
        snapshot[key]=dict(clock=check,actors=match(a/'poses.csv',b/'poses.csv',IDENTITY))
        for folder in [a,b]:
            name=folder.name
            frames=list(rows(folder/'frames.csv'))
            role='height' if folder==a else 'lower'
            pitch='pitch' if folder==a else 'tilt'
            ensure(all(abs(float(r['height'])-pair[role])<1e-4 and abs(float(r['pitch'])-pair[pitch])<1e-4
                   and float(r['fov'])==45 and float(r['offset'])==0 for r in frames),'wrong pose')
            ensure('Recorded '+name+' count='+str(len(frames)) in capture,'unsealed stream')
            p=out/'score'/name
            f=out/'camera'/name
            if not (p/'summary.json').is_file():annotate(folder,p)
            summary=read(p/'summary.json')
            ensure(summary['frames']==len(frames) and all(digest(p/q)==h for q,h in summary['files'].items())
                    and all(digest(folder/q)==h for q,h in summary['source'].items()),'table drift')
            if not f.exists():make_feed(folder,f)
            ensure(summary['sha_rgb']==digest(f/'rgb.raw') and len(Feed(f))==len(frames),'colour feed')
            print(name,len(frames),summary['accepted'],'boxes, maximum error',summary['max_pixel_error'],flush=True)
    history=set(q['rgb_sha256'] for q in rows(VISION/'evidence/frames.csv'))
    prints=[]
    for name in expected:
        feed=Feed(out/'camera'/name)
        for i,raw in enumerate(feed.raw):
            h=sha256(raw).hexdigest()
            prints.append((name,i,h,int(h in history)))
    ensure(len(prints)==config['images'],'incomplete RGB inventory')
    write_csv(out/'digests.csv','clip frame sha256 prior',prints)
    audit=dict(session=path,sealed=expected,snapshot=snapshot,versions=versions,log=digest(root/'player.log'),
            capture=digest(root/'capture.log'),diagnostics=dict(diags),layout=digest(LOCK),
            inventory=digest(out/'digests.csv'),identical_to_prior=sum(r[3] for r in prints))
    report=out/'audit'/(path+'.json')
    if report.is_file():ensure(read(report)==audit,'original capture changed')
    else:to_json(report,audit)


def replay(path,config):
    # Replay in a fresh Python process. Only RGB, pose calibration, the
    # timebase and model files are required as inputs.
    dest=WORK/path
    cfg=read(dest/'corpus/audit'/(path+'.json'))
    model=ROOT/'build/regional/vision/models/units02/lens.onnx'
    ensure(cfg['layout']==digest(LOCK) and digest(model)==config['weights'],'optical input mismatch')
    command=[sys.executable,'-B','-u',str(VISION/'replay.py'),'--model',str(model),'--kind','lens',
             '--device',config['device'],'--threads',str(config['threads']),'--out',str(dest/'predictions')]
    command.extend(str(dest/'corpus/camera'/k) for k in cfg['sealed'])
    subprocess.run(command,check=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--only',choices=['seal','replay'])
    a=p.parse_args()
    ensure(bool(re.fullmatch('[A-Za-z0-9_-]{1,32}',a.name)),'invalid directory')
    layout=validate()
    if a.only!='replay':seal(a.name,layout)
    if a.only!='seal':replay(a.name,layout)
