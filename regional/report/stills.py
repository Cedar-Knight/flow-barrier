"""Extract unchanged game images for figures. Select from journals, not screenshots."""
from __future__ import annotations
import argparse
from bisect import bisect_left
import csv
import json
from pathlib import Path
import subprocess
import sys
import numpy as np
from collections import defaultdict
from hashlib import sha256

REG=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REG/'vision'))
from optics import BYTES,Camera
ROOT=REG.parent
S=ROOT/'build/regional/sight'
V=ROOT/'build/regional/vision'
TARGET=REG/'sight/figures'


def load(path):return json.loads(path.read_text(encoding='utf8'))


def table(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)


def image(ff,args,output):
    cmd=[str(ff),'-v','error','-nostdin','-xerror','-threads','2']
    path=TARGET/(output+'.png')
    data=subprocess.check_output(cmd+args+['-map','0:v:0','-frames:v','1','-pix_fmt','rgb24','-threads','1',
               '-f','image2pipe','-vcodec','png','pipe:1'])
    if data[:8]!=b'\x89PNG\r\n\x1a\n':raise ValueError('invalid exposure')
    if path.exists():
        if path.read_bytes()!=data:raise ValueError('different exposure '+output)
    else:path.write_bytes(data)
    return sha256(data).hexdigest()


def optical(ff,session='eye03'):
    p=S/session
    data=defaultdict(list)
    for r in table(p/'evaluation-0.csv'):
        if int(r['round'])==1 and int(r['vehicle']) and abs(float(r['heading']))>.75:
            forward=float(r['x'])+25
            if 14<=forward<=40:data[int(r['frame'])].append(int(float(r['heading'])>0))
    packets=[v for v in table(p/'optical.csv') if v['round']=='1' and v['site']=='0']
    if next(table(p/'run-01-Morning/setup.csv'))['policy']!='Vision1':raise ValueError('one central camera')
    # First maximum simultaneous coverage in the two directions before any move.
    close=int(next(table(p/'run-01-Morning/changes.csv'))['closed'])
    def quality(k):
        signs=data[k]
        return (min(signs.count(0),signs.count(1)),len(signs),-k)
    i=max((k for k in data if float(packets[k]['t'])<close),key=quality)
    if quality(i)[0]==0:raise ValueError('no bilateral traffic')
    name='camera-1-0.mkv'
    check=load(p/'films.json')[name]
    proof=load(p/'proof.json')
    if check['rgb']!=proof['rgb']['camera-1-0.raw'] or sha256((p/name).read_bytes()).hexdigest()!=check['compressed']:
        raise ValueError('unverified frame source')
    sha=image(ff,['-i',str(p/name),'-vf',r'select=eq(n\,'+str(i)+')'],'central')
    c=Camera(9,24,45,float(packets[i]['offset']))
    gates=c.project([[0,0,20],[0,0,30]])[:,1]
    source=S/'readbacks'/session/'units02'/'r01s0.npz'
    with np.load(source) as v:
        a,b=v['offsets'][i:i+2]
        boxes=[r[:5].tolist() for r in v['boxes'][a:b] if r[4]>=.55 and r[7]<.5 and r[8]<.5]
    return dict(still='central.png',sha=sha,frame=i,source=check['rgb'],session=session,box_threshold=.55,
         gates=gates.tolist(),boxes=boxes,clock=float(packets[i]['t']))


def city(ff,args):
    refs=list(table(V/'evaluation/units02-holdout/reference.csv'))
    # First unobstructed hit and first occluded miss in different cities.
    first=next(r for r in refs if r['key'].startswith('crew') and r['matched'] and r['occluded']=='False')
    second=next(r for r in refs if r['key'].startswith('dam') and not r['matched'] and r['occluded']=='True')
    out=[]
    for desc,r in (('counted',first),('missed',second)):
        k=r['key'];p=V/'corpus/camera'/k
        feed=list(table(p/'mount.csv'));times=[float(q['time']) for q in feed]
        i=bisect_left(times,float(r['stop']))
        digest=image(ff,['-f','rawvideo','-video_size','640x360','-pixel_format','rgb24','-skip_initial_bytes',
                    str(i*BYTES),'-i',str(p/'rgb.raw'),'-vf','vflip'],desc)
        c=Camera.at(feed[i])
        gates=c.project([[0,0,20],[0,0,30]])[:,1]
        anchor=c.project([[float(r['x']),0,30 if r['sign']=='1' else 20]])[0,:2]
        out.append(dict(still=desc+'.png',sha=digest,frame=i,key=k,passage=r,anchor=anchor.tolist(),
                    gates=gates.tolist(),clock=times[i]))
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ffmpeg',required=True,type=Path)
    p.add_argument('--city',action='store_true')
    args=p.parse_args()
    TARGET.mkdir(parents=True,exist_ok=True)
    tag='city' if args.city else 'road'
    result=city(args.ffmpeg,args) if args.city else [optical(args.ffmpeg)]
    (TARGET/(tag+'.json')).write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='ascii',newline='\n')
    for r in result:print(r['still'],r['frame'],r['clock'],r['sha'])
