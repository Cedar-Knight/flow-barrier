"""Export each causal poll's actual camera image for an offline width audit."""
from __future__ import annotations
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from plan_road import AREA,BASE,REG,OUT,PLAN,read,records,ensure,digest,put,encode
import numpy as np
sys.path.insert(0,str(REG/'vision'))
from optics import Camera,BYTES

GALLERY=AREA/'gallery'


def pictures(reader,raw,hashes,ids):
    with raw.open('rb') as f:
        frames=[]
        for i in ids:
            f.seek(i*BYTES)
            block=f.read(BYTES)
            ensure(len(block)==BYTES and sha256(block).hexdigest()==hashes[i],'original frame changed')
            frames.append(block)
    # The game exports rows from the bottom. FFmpeg preserves the sensor colour data.
    common=[str(reader),'-nostdin','-v','error','-xerror','-threads','2']
    payload=b''.join(frames)
    encoded=subprocess.check_output(common+['-f','rawvideo','-pixel_format','rgb24','-video_size','640x360',
               '-i','pipe:0','-vf','vflip','-map','0:v:0','-threads','2','-pix_fmt','yuvj444p',
               '-q:v','3','-c:v','mjpeg','-f','image2pipe','pipe:1'],input=payload)
    decoded=subprocess.check_output(common+['-f','mjpeg','-i','pipe:0','-vf','vflip','-map','0:v:0',
                       '-pix_fmt','rgb24','-threads','2','-f','rawvideo','pipe:1'],input=encoded)
    ensure(len(decoded)==len(payload),'invalid JPEG length')
    def matrix(buffer):return np.frombuffer(buffer,np.uint8).reshape((-1,BYTES)).astype(np.int16)
    errors=np.abs(matrix(payload)-matrix(decoded)).mean(axis=1)
    ensure(np.max(errors)<8,'image verification failed')
    split=encoded.split(b'\xff\xd9')
    ensure(len(split)==len(ids)+1 and split[-1]==b'' and all(v.startswith(b'\xff\xd8') for v in split[:-1]),'JPEG sequence')
    return [(base64.b64encode(blob+b'\xff\xd9').decode('ascii'),round(float(err),5))
            for blob,err in zip(split[:-1],errors,strict=True)]


def make(area,ff):
    report=read(OUT/(area+'.json'))
    sites=read(REG/area/'layout.json')['pairs']
    bands=read(PLAN)['bands'][area]
    base=BASE/area/report['name']/'corpus'
    frames=records(base/'digests.csv')
    path=OUT/(area+'-polls.csv')
    ensure(digest(path)==report['polls'],'poll proof')
    journal=records(path)
    groups=[];proof=[]
    for rank,site in enumerate(sites,1):
        for arm in ('high','low'):
            key=site[arm]
            lookup={int(r['frame']):r['sha256'] for r in frames if r['clip']==key}
            listing=[r for r in journal if r['clip']==key]
            ids=[int(x['frame']) for x in listing]
            d=base/'camera'/key
            mounts=records(d/'mount.csv')
            camera=Camera.at(mounts[0])
            ensure(len(lookup)==len(mounts)==512 and len(ids)==len(set(ids)),'camera or decision order')
            def corners(width):
                xyz=[[s*width,0,z] for s,z in [(-1,14),(-1,40),(1,40),(1,14)]]
                return camera.project(xyz)[:,:2].round(3).tolist()
            cases=[]
            stills=pictures(ff,d/'rgb.raw',lookup,ids)
            for r,i,(jpg,err) in zip(listing,ids,stills,strict=True):
                stamp=float(r['stamp'])
                t=int(r['t'])
                ensure(float(mounts[i]['time'])==stamp<=t and
                       (i==511 or float(mounts[i+1]['time'])>t),'poll frame')
                ensure(Camera.at(mounts[i])==camera,'moving diagnostic rig')
                data=[[int(r[k]),*[float(r[k+'_'+f]) for f in ('stock_f','stock_b','pairs_f','pairs_b')]]
                       for k in ('base','road','ref')]
                cases.append(dict(t=t,id=i,at=round(stamp,2),valid=int(r['usable']),measure=data,image=jpg))
                proof.append(dict(clip=key,poll=t,frame=i,source=lookup[i],jpeg=sha256(base64.b64decode(jpg)).hexdigest(),mae=err))
            groups.append(dict(rank=rank,key=key,height=camera.height,segment=site['segment'],frames=cases,
                           wide=corners(8.75),road=corners(bands[key]),width=2*bands[key]))
    bundle=dict(area=area,groups=groups,summary=report['summary'])
    p=GALLERY/(area+'.json')
    put(p,json.dumps(bundle,sort_keys=True,allow_nan=False,separators=(',',':')))
    out=dict(area=area,hash=digest(p),polls=report['polls'],pictures=proof)
    put(OUT/(area+'-stills.json'),encode(out))
    print(area,len(proof),'polls, max absolute RGB error averaged per frame',max(s['mae'] for s in proof),digest(p))


if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--ffmpeg',type=Path,required=True)
    args.add_argument('area',choices=['confirm','curb'])
    opt=args.parse_args()
    make(opt.area,opt.ffmpeg)
