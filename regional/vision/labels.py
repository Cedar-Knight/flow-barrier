"""Offline labelling only. Decode the engine's mesh-ID, no-street and tile passes.

The independent list of all bodies remains available for missed-crossing
evaluation. Only sufficiently visible targets receive positive detector labels.
"""
from __future__ import annotations
import argparse
import csv
import gzip
import io
import json
import hashlib
import os
import sys
from pathlib import Path
from collections import Counter
import numpy as np
import cv2
from scipy import ndimage
from optics import Camera,W,H,BYTES
from frames import Feed,FIELDS
from plan import BATCHES,BASE,digest
from sites import CITIES
from records import check,rows,to_json,write_csv
from diagnostics import inspect_log

WORK=BASE.parents[1]/'build/regional/vision'
PALETTE=(2,13,37,75,131,206)
D=np.full(256,255,np.uint8)
D[0]=0
D[list(PALETTE)]=np.arange(6,dtype=np.uint8)
TARGETS='frame slot track role model x y z fx fz length width height px py x0 y0 x1 y1 pixels ideal visibility clipped occluded static_lost eligible keep reason'.split()
SCORE='frame n_world n_visible n_keep n_hidden n_cut n_occluded n_parked n_trailers day hour rain fog exposure ref_delta reprojection_px aligned_px foreground_px'.split()
PROOF='frame slot track pixels changed fraction'.split()


def inventory():
    plan=json.loads((BATCHES/'manifest.json').read_text(encoding='ascii'))
    for k,value in plan['files'].items():check(digest(BASE/k)==value,'Capture plan changed '+k)
    all_seq={v['key']:v for v in plan['sequences']}
    check(len(all_seq)==len(plan['sequences']),'Duplicate sequence')
    return all_seq


def raw(folder,tag,n):
    p=folder/(tag+'.raw')
    check(p.stat().st_size==n*BYTES,'Incomplete '+str(p))
    return np.memmap(p,dtype='u1',mode='r',shape=(n,H,W,3))


def identifiers(img,slots):
    colors=cv2.LUT(img,D)
    check(int(colors.max())<=5,'ID palette damaged')
    encoded=colors[:,:,0]+6*colors[:,:,1]+36*colors[:,:,2]
    check(int(encoded.max())<=slots,'Mask outside inventory')
    return encoded


def payload(items,fields):
    buf=io.StringIO()
    wr=csv.writer(buf,lineterminator='\n')
    wr.writerow(fields)
    wr.writerows(items)
    return gzip.compress(buf.getvalue().encode('ascii'),compresslevel=4,mtime=0)


def make_feed(folder,target):
    data=list(rows(folder/'frames.csv'))
    check(target!=folder,'Separate sensor directory required')
    if target.exists():raise FileExistsError(target)
    target.mkdir(parents=True)
    tick=[]
    first=float(data[0]['reference'])+float(data[0]['timer'])
    for i,r in enumerate(data):
        check(i==int(r['frame']),'Missing frame')
        t=float(r['reference'])+float(r['timer'])-first
        tick.append([i,round(t,6),*[r[k] for k in FIELDS[2:]]])
    write_csv(target/'mount.csv',FIELDS,tick)
    os.link(folder/'rgb.raw',target/'rgb.raw')
    check(len(Feed(target))==len(data),'Sensor count')
    check(set(q.name for q in target.iterdir())=={'rgb.raw','mount.csv'},'Feed leakage')


def vec(a,keys):
    return np.array([[float(v[k]) for k in keys.split()] for v in a],float).reshape((-1,len(keys.split())))


def bodies(cam,info):
    loc=vec(info,'x y z')
    pix=cam.project(loc)
    direct=vec(info,'px py depth')
    valid=(direct[:,2]>4)&(direct[:,0]>-100)&(direct[:,0]<W+100)&(direct[:,1]>-100)&(direct[:,1]<H+100)
    error=np.linalg.norm((direct-pix)[valid,:2],axis=1).max(initial=0.)
    check(error<.12 and np.isfinite(error),'Bad reprojection '+str(error))
    c=vec(info,'cx cy cz');size=vec(info,'w h l')
    axes=vec(info,'rx ry rz ux uy uz fx fy fz').reshape((-1,3,3))
    check(np.max(np.abs(axes@np.transpose(axes,(0,2,1))-np.eye(3)),initial=0)<.015,'Body rotation')
    check((size>0).all() and np.isfinite(size).all(),'Body extents')
    side=np.asarray([[x,y,z] for x in (-.5,.5) for y in (-.5,.5) for z in (-.5,.5)])
    corner=loc[:,None,:]+(c[:,None,:]+size[:,None,:]*side[None])@axes
    points=cam.project(corner)
    clipped=((points[:,:,0]<0)|(points[:,:,0]>W)|(points[:,:,1]<0)|(points[:,:,1]>H)|(points[:,:,2]<.5)).any(1)
    return float(error),clipped,points


def dimensions(blob,k):
    if not k:return []
    return ndimage.find_objects(blob,max_label=k)


def annotate(folder,out):
    """Validate every pass, then publish per-object, per-frame and QA tables."""
    frames=list(rows(folder/'frames.csv'))
    n=len(frames)
    sources={key:raw(folder,key,n) for key in ('rgb','id','over','atlas')}
    test=raw(folder,'checks',sum(int(r['proof'])>=0 for r in frames))
    models={int(r['model']):r for r in rows(folder/'models.csv')}
    check(all(int(r['layer'])==12 for r in models.values()),'Vehicle layer changed')
    actors=[[] for _ in range(n)]
    for r in rows(folder/'poses.csv'):actors[int(r['frame'])].append(r)
    truth=[];proof=[];scores=[];examples=[]
    prev=-1;last=-1.;j=0
    photo=hashlib.sha256()
    masks=hashlib.sha256()
    checks=hashlib.sha256()
    total_support=[0,0]
    reasons=Counter()
    obs=set()
    for i,(frame,batch) in enumerate(zip(frames,actors)):
        cam=Camera.at(frame)
        m=len(batch)
        now=float(frame['reference'])+float(frame['timer'])
        check(i==int(frame['frame']) and prev<int(frame['unity']) and last<now and m==int(frame['draws']),'Frame/pose mismatch')
        check([int(v['slot']) for v in batch]==list(range(1,m+1)) and
              len({int(v['track']) for v in batch})==m,'Duplicate or missing body')
        gap=round(now-last,6) if i else 0
        prev=int(frame['unity']);last=now
        error,cut,boxes=bodies(cam,batch)
        photo.update(sources['rgb'][i])
        for k in ('id','over','atlas'):masks.update(sources[k][i])
        mask=identifiers(sources['id'][i],m)
        before=identifiers(sources['over'][i],m)
        tiles=identifiers(sources['atlas'][i],m)
        nvis,notown,solo=[np.bincount(img.ravel(),minlength=m+1) for img in (mask,before,tiles)]
        objects=dimensions(mask,m)
        support=foreground=0
        delta=None
        if int(frame['proof'])>=0:
            check(j==int(frame['proof']),'Proof index')
            checks.update(test[j])
            delta=cv2.absdiff(sources['rgb'][i],test[j]).max(axis=2)>4
            changed=np.bincount(mask[delta],minlength=m+1)
            j+=1
        local=Counter()
        for k,r in enumerate(batch,1):
            slot=int(r['slot']);track=int(r['track']);model=int(r['model'])
            parked=int(r['parked'])==1
            check((track<0)==parked and model in models,'Life or model')
            role=2 if parked else int(int(r['leader'])!=0 or models[model]['type']=='CarTrailerAI')
            local['parked']+=int(role==2);local['trailers']+=int(role==1)
            area=int(nvis[k]);uncovered=int(notown[k])
            scale=float(r['scale'])
            check((scale>0)==(int(r['tile'])>=0)==bool(int(r['visible_2d'])),'Projection tile')
            approx=round(float(solo[k])/scale,3) if scale>0 else 0
            frac=min(1.,area/max(1,approx)) if approx>0 else 0
            occ=uncovered<.72*approx or area<.72*uncovered
            static=max(0,uncovered-area)
            clipped=bool(cut[k-1])
            # A face pointing out of frame can cover the image without a
            # usable projected centre. Preserve it for visibility diagnostics.
            if area:
                y,x=objects[k-1];u,v,u1,v1=x.start,H-y.stop,x.stop,H-y.start
                local['visible']+=1
                if delta is not None:
                    hits=int(changed[k])
                    proof.append((i,k,track,area,hits,round(hits/area,6)))
                    foreground+=area;support+=hits
                if scale>0:
                    corners=boxes[k-1]
                    minimum=corners[:,:2].min(0);maximum=corners[:,:2].max(0)
                    check(minimum[0]-6<=u and minimum[1]-6<=v and maximum[0]+6>=u1 and maximum[1]+6>=v1,
                          f'ID outside projection at {i} / {k}')
            else:u=v=u1=v1=0
            if scale>0:
                local['hidden']+=int(not area)
                local['cut']+=int(clipped)
                local['occluded']+=int(occ and not clipped)
            x,y,z=[float(r[q]) for q in ('x','y','z')]
            px,py=float(r['px']),float(r['py'])
            eligible=role==0 and abs(x)<=12 and abs(y)<3 and 10<=z<=50 and abs(float(r['fz']))>.75
            if not scale:reason='outside'
            elif not area:reason='hidden'
            elif area<66 or min(u1-u,v1-v)<5:reason='small'
            elif clipped and (not 0<px<W or not 0<py<H or frac<.53):reason='cut'
            elif frac<.30:reason='occluded'
            elif not 1<z<95:reason='depth'
            else:reason='visible'
            keep=int(reason=='visible')
            reasons[reason]+=1;local['keep']+=keep
            if keep:obs.add(track)
            truth.append((i,k,track,role,model,x,y,z,r['fx'],r['fz'],r['l'],r['w'],r['h'],px,py,
                          u,v,u1,v1,area,approx,round(frac,5),int(clipped),int(occ),static,
                          int(eligible),keep,reason))
        total_support[0]+=support;total_support[1]+=foreground
        scores.append((i,m,local['visible'],local['keep'],local['hidden'],local['cut'],local['occluded'],
                     local['parked'],local['trailers'],1-int(frame['night']),frame['hour'],frame['rain'],
                     frame['fog'],frame['exposure'],gap,round(error,7),support,foreground))
    check(j==len(test) and n>0,'No reference')
    out.mkdir(parents=True,exist_ok=False)
    (out/'bodies.csv.gz').write_bytes(payload(truth,TARGETS))
    write_csv(out/'audit.csv',SCORE,scores)
    write_csv(out/'proof.csv',PROOF,proof)
    for fn in ('poses.csv','models.csv','frames.csv'):
        (out/(fn+'.gz')).write_bytes(gzip.compress((folder/fn).read_bytes(),compresslevel=4,mtime=0))
    d=np.array([s[14] for s in scores[1:]])
    report=dict(sequence=folder.name,frames=n,objects=len(truth),accepted=reasons['visible'],
                accepted_tracks=len(obs),counts=dict(reasons),seconds='reference frames only',
                start=float(frames[0]['reference'])+float(frames[0]['timer']),end=last,
                max_gap=float(d.max(initial=0)),median_gap=round(float(np.median(d)),5) if len(d) else 0,
                max_pixel_error=max(s[15] for s in scores),proof_frames=len(test),
                supported=total_support[0],examined=total_support[1],
                support=round(total_support[0]/total_support[1],6) if total_support[1] else None,
                sha_rgb=photo.hexdigest(),sha_masks=masks.hexdigest(),sha_ref=checks.hexdigest(),
                source={k:digest(folder/k) for k in ('poses.csv','models.csv','frames.csv')},
                files={k.name:digest(k) for k in out.iterdir()})
    to_json(out/'summary.json',report)
    return report


def check_plan(batch,index):
    key=batch[1].split(',')[0]
    city=index[key]['city']
    frozen=(BATCHES/(city+'.txt')).read_text(encoding='ascii').splitlines()
    start=frozen.index(batch[1])
    check(start>0 and CITIES[city]==batch[0] and frozen[start:start+len(batch)-1]==batch[1:],
          'Split or camera changed in a restarted batch')


def run(root,out,names=None,survey=False,prefix=False):
    cv2.setNumThreads(1)
    index=inventory()
    batch=(root/'batch.txt').read_text(encoding='ascii').strip().splitlines()
    jobs=[q.split(',') for q in batch[1:]]
    log=(root/'capture.log').read_text(encoding='utf8')
    if any(q[0] in index for q in jobs):check_plan(batch,index)
    if survey:
        if prefix:
            completed=[q for q in jobs if 'Recorded '+q[0]+' count='+q[2]+'\n' in log]
            check('INTERRUPTED' in log and 0<len(completed)<len(jobs) and completed==jobs[:len(completed)] and
                  all((out/'score'/q[0]/'summary.json').exists() for q in completed),'No sealed prefix')
            jobs=completed
        else:
            check('COMPLETE sessions='+str(len(jobs)) in log,'Session incomplete')
        check('Exit dedicated study' in log and 'ERROR' not in log,'Session exception')
        fields=list(inspect_log(root))
        check(not any(list(fields[0][1].values())[:5]),'Engine exception before shutdown')
        to_json(out/'audit'/(root.name+'.json'),dict(raw_log=digest(root/'player.log'),
                capture=digest(root/'capture.log'),diagnostics=dict(fields),versions=list(rows(root/'versions.csv')),
                plan=batch,sealed=[q[0] for q in jobs],interrupted=prefix))
    source={item['Name']:item['SHA256'].lower() for item in rows(root/'versions.csv')}
    for f in (BASE/'game').glob('*.cs'):check(source[f.name]==digest(f),'Capture code mismatch')
    for config in jobs:
        key=config[0]
        if names and key not in names:continue
        check('Recorded '+key+' count='+config[2] in log,'Not complete '+key)
        p=out/'score'/key;feed=out/'camera'/key
        if p.is_dir() and feed.is_dir() and (p/'summary.json').exists():
            prior=json.loads((p/'summary.json').read_text())
            check(all(digest(root/key/f)==h for f,h in prior['source'].items()) and
                  digest(root/key/'rgb.raw')==prior['sha_rgb'] and len(Feed(feed))==prior['frames'],'Different source')
            print('Identical',key,flush=True)
            continue
        result=annotate(root/key,p)
        make_feed(root/key,feed)
        check(len(Feed(feed))==int(config[2]),'Capture length')
        print(key,*[result[t] for t in ('frames','accepted','accepted_tracks','support','max_pixel_error','max_gap')],flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('root',type=Path)
    ap.add_argument('--out',type=Path,default=WORK/'corpus')
    ap.add_argument('--names',nargs='+')
    ap.add_argument('--complete',action='store_true')
    ap.add_argument('--sealed-prefix',action='store_true',help='audit previously decoded, complete clips before a manual interruption')
    args=ap.parse_args()
    run(args.root,args.out,args.names,args.complete or args.sealed_prefix,args.sealed_prefix)
