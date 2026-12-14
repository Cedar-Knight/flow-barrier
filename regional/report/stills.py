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


def optical(ff,session='eye03',formal=False):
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
    proof=load(p/'proof.json')
    title='central' if not formal else 'field'
    if formal:
        raw=p/'camera-1-0.raw'
        check={'rgb':proof['rgb'][raw.name]}
        h=sha256()
        with raw.open('rb') as file:
            for part in iter(lambda:file.read(1048576),b''):h.update(part)
        if h.hexdigest()!=check['rgb']:raise ValueError('camera digest')
        sha=image(ff,['-f','rawvideo','-video_size','640x360','-pixel_format','rgb24',
                  '-skip_initial_bytes',str(i*BYTES),'-i',str(raw),'-vf','vflip'],title)
        confirm(ff,title+'.png',raw,i)
    else:
        check=load(p/'films.json')[name]
        if check['rgb']!=proof['rgb']['camera-1-0.raw'] or sha256((p/name).read_bytes()).hexdigest()!=check['compressed']:
            raise ValueError('unverified frame source')
        sha=image(ff,['-i',str(p/name),'-vf',r'select=eq(n\,'+str(i)+')'],title)
    c=Camera(9,24,45,float(packets[i]['offset']))
    gates=c.project([[0,0,20],[0,0,30]])[:,1]
    source=S/'readbacks'/session/'units02'/'r01s0.npz'
    with np.load(source) as v:
        a,b=v['offsets'][i:i+2]
        boxes=[r[:5].tolist() for r in v['boxes'][a:b] if r[4]>=.55 and r[7]<.5 and r[8]<.5]
    return dict(still=title+'.png',sha=sha,frame=i,source=check['rgb'],session=session,box_threshold=.55,
         gates=gates.tolist(),boxes=boxes,clock=float(packets[i]['t']))


def formal_stills(ff):
    session='field01local'
    p=S/session
    picture=optical(ff,session,True)
    home=p/'run-01-Morning'
    first=next(table(home/'changes.csv'))
    expected=load(p/'verified.json')[session]['rounds'][0]
    if expected['files']['changes']!=sha256((home/'changes.csv').read_bytes()).hexdigest():
        raise ValueError('action hash')
    journal=(REG/'sight/dev/Playback.cs').read_text(encoding='utf8')
    targets=list(map(int,journal.split('int[] targets={',1)[1].split('}',1)[0].split(',')))
    shots=[picture]
    for i,label in [(5,'drive'),(6,'spine'),(10,'borrow')]:
        time=targets[i]
        if not int(first['empty'])<time<int(first['inverted']) and label!='borrow':
            raise ValueError('not a movement')
        if label=='borrow' and not int(first['opened'])<time<int(expected['loans'][1][2]):
            raise ValueError('not an open lane')
        src=p/f'view-1-{i}.png'
        raw=src.read_bytes()
        import struct
        if struct.unpack('>II',raw[16:24])!=(1600,900):raise ValueError('screenshot dimensions')
        dest=TARGET/(label+'.png')
        if dest.is_file():
            if dest.read_bytes()!=raw:raise ValueError('unaltered player source')
        else:
            with dest.open('xb') as stream:stream.write(raw)
        shots.append(dict(still=dest.name,source=src.name,session=session,clock=time,
                          frame=i,sha=sha256(raw).hexdigest(),nominal_capture_tick=True))
    return shots


def confirm(ff,still,source,frame):
    """Check every channel against the original bottom-up render target."""
    data=subprocess.check_output([str(ff),'-v','error','-threads','1','-i',str(TARGET/still),
                 '-vf','vflip','-threads','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'])
    with source.open('rb') as f:
        f.seek(frame*BYTES)
        if len(data)!=BYTES or data!=f.read(BYTES):raise ValueError('pixel ordering '+str(frame))
    return sha256(data).hexdigest()


def night(ff):
    # All night sites, same sample ordinal. No score-dependent frame search.
    selected=[r for r in table(REG/'vision/evidence/clips.csv') if r['split']=='test' and int(r['night'])]
    out=[]
    for row in selected:
        key=row['sequence']
        p=V/'corpus/camera'/key
        feed=list(table(p/'mount.csv'))
        if len(feed)!=int(row['night']):raise ValueError('partial night')
        i=len(feed)//2
        name='night-'+key
        digest=image(ff,['-f','rawvideo','-video_size','640x360','-pixel_format','rgb24','-skip_initial_bytes',
                    str(i*BYTES),'-i',str(p/'rgb.raw'),'-vf','vflip'],name)
        proof=confirm(ff,name+'.png',p/'rgb.raw',i)
        gates=Camera.at(feed[i]).project([[0,0,20],[0,0,30]])[:,1]
        out.append(dict(still=name+'.png',sha=digest,frame=i,key=key,original=proof,
                        gates=gates.tolist(),clock=float(feed[i]['time'])))
    return out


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
        confirm(ff,desc+'.png',p/'rgb.raw',i)
        c=Camera.at(feed[i])
        gates=c.project([[0,0,20],[0,0,30]])[:,1]
        anchor=c.project([[float(r['x']),0,30 if r['sign']=='1' else 20]])[0,:2]
        out.append(dict(still=desc+'.png',sha=digest,frame=i,key=k,passage=r,anchor=anchor.tolist(),
                    gates=gates.tolist(),clock=times[i]))
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ffmpeg',required=True,type=Path)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--city',action='store_true')
    mode.add_argument('--night',action='store_true')
    mode.add_argument('--game',action='store_true')
    args=p.parse_args()
    TARGET.mkdir(parents=True,exist_ok=True)
    if args.game:tag,result='field',formal_stills(args.ffmpeg)
    elif args.night:tag,result='night',night(args.ffmpeg)
    elif args.city:tag,result='city',city(args.ffmpeg,args)
    else:tag,result='road',[optical(args.ffmpeg)]
    dest=TARGET/(tag+'.json')
    data=(json.dumps(result,indent=2,sort_keys=True)+'\n').encode('ascii')
    if dest.is_file():
        if dest.read_bytes()!=data:raise ValueError('existing image record changed')
    else:
        with dest.open('xb') as f:f.write(data)
    for r in result:print(r['still'],r['frame'],r['clock'],r['sha'])
