"""One side-by-side movie. Both views of an exposure share a video frame."""
from __future__ import annotations
from bisect import bisect_left
import argparse
from pathlib import Path
import json
import subprocess
import sys
import numpy as np
from experiment import HERE,ROOT,WORK,VISION,OUT,LOCK,read,ensure,digest
from recheck import rows,compile_metrics
sys.path.insert(0,str(VISION))
sys.path.insert(1,str(VISION.parent/'graph'))
from frames import Feed
from records import to_json

FPS=15
SIZE='1280x360'
DEV=ROOT/'build/regional/vision'
NAME='Tidal-Mounts'
HEIGHTS=('high','low')


def source(sync):
    if sync:
        entries=[]
        for key in ('garden01','garden03','garden04'):
            e=[dict(z,clip=key,event=z['id'],track=z['token'])
               for z in rows(DEV/'evaluation/units02-wide/reference.csv') if z['key']==key]
            stats=next(r for r in rows(VISION/'evidence/performance.csv')
                        if r['trial']=='units02-wide' and r['level']=='sequence' and r['group']==key)
            view=dict(matched=int(stats['matched']),extra=int(stats['false']),true=int(stats['true']),
                      f1=float(stats['f1']),wape=float(stats['volume_wape']),far_loss=None)
            entries.append((dict(id=key,high=key,low=key,location=key),[e,e],dict(high=view,low=view)))
        return DEV/'corpus',entries
    info=read(OUT/'summary.json')
    ensure(info==compile_metrics(OUT),'measurement drift')
    entries=[]
    for site in read(LOCK)['pairs']:
        legs=[[x for x in rows(OUT/'events.csv') if x['clip']==site[k]] for k in HEIGHTS]
        entries.append((site,legs,info['sites'][site['id']]))
    return WORK/info['name']/'corpus',entries


def encode(exe,path,work,corpus,pairs):
    ensure(not path.exists(),'video already exists')
    meta=work/'chapters.txt'
    lines=[';FFMETADATA1','title=Tidal Sight | Matched views']
    records=[];n=0
    for p,*_ in pairs:
        headers=[]
        for role in HEIGHTS:
            clip=p[role]
            raw=corpus/'camera'/clip/'rgb.raw'
            r=read(corpus/'score'/clip/'summary.json')
            ensure(r['sha_rgb']==digest(raw),'wrong image source')
            headers.append(dict(clip=clip,length=r['frames'],digest=r['sha_rgb']))
        count=headers[0]['length']
        ensure(headers[1]['length']==count,'unequal frame count')
        lines.extend(['[CHAPTER]',f'TIMEBASE=1/{FPS}',f'START={n}',f'END={n+count}',
                      'title='+p['id']+' / '+p['location']])
        records.append(dict(site=p['id'],fromFrame=n,count=count,sources=headers))
        n+=count
    meta.write_text('\n'.join(lines)+'\n',encoding='ascii',newline='\n')
    cmd=[str(exe),'-hide_banner','-v','error','-nostdin','-xerror','-threads','2']
    full=cmd+['-n','-f','rawvideo','-video_size',SIZE,'-pixel_format','rgb24','-framerate',str(FPS),
           '-i','pipe:0','-f','ffmetadata','-i',str(meta),'-map','0:v:0','-map_metadata','1','-map_chapters','1',
           '-an','-fps_mode:v','passthrough','-enc_time_base:v','1:15','-c:v','libx264','-threads','3',
           '-g','30','-crf','14','-preset','fast','-pix_fmt','yuv420p','-movflags','+faststart',str(path)]
    with subprocess.Popen(full,stdin=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        for r in records:
            a,b=[Feed(corpus/'camera'/f['clip']) for f in r['sources']]
            ensure(len(a)==len(b)==r['count'],'input length')
            for i in range(len(a)):
                ta,u=a[i];tb,v=b[i]
                ensure(ta.time==tb.time and ta.frame==tb.frame==i,'mismatched cameras')
                proc.stdin.write(np.concatenate((u,v),axis=1).tobytes())
        proc.stdin.close()
        ensure(proc.wait()==0,'encoding failed')
    meta_out=subprocess.check_output(cmd+['-i',str(path),'-f','ffmetadata','pipe:1'],text=True)
    ensure(meta_out.count('[CHAPTER]')==len(pairs),'chapters')
    # Decode every frame. Compare a 1/8 grid across both halves against the
    # exact source images in presentation order, including the final frame.
    errors=[]
    scan=cmd+['-i',str(path),'-map','0:v:0','-pix_fmt','rgb24','-f','rawvideo','pipe:1']
    with subprocess.Popen(scan,stdout=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        for r in records:
            a,b=[Feed(corpus/'camera'/f['clip']) for f in r['sources']]
            for i in range(len(a)):
                buf=proc.stdout.read(1280*360*3)
                rgb=np.frombuffer(buf,dtype=np.uint8).reshape(360,1280,3)
                frame=[]
                for side,stream in enumerate((a,b)):
                    x=rgb[::8,side*640:(side+1)*640:8]
                    expected=stream[i][1][::8,::8]
                    frame.append(float(np.abs(x.astype(np.int16)-expected).mean()))
                errors.append(frame)
        ensure(not proc.stdout.read(1) and proc.wait()==0,'video length mismatch')
    maximum=float(np.max(errors))
    ensure(maximum<16 and len(errors)==n,'large colour or alignment error')
    to_json(work/'video.json',dict(movie=digest(path),frames=n,views=2*n,clips=records,frame_rate=FPS,
            max_error=maximum,mean_error=float(np.mean(errors)),code=digest(Path(__file__))))
    print(path,n,'decoded frames, worst sampled deviation',round(maximum,3))


def page(video,work,corpus,cases,sync):
    record=read(work/'video.json')
    ensure(digest(video)==record['movie'],'video changed')
    parts=[]
    for (p,events,stats),r in zip(cases,record['clips'],strict=True):
        ensure(p['id']==r['site'],'scene order')
        eyes=[];cams=[];timeline=[]
        for h,(k,z) in enumerate(zip(HEIGHTS,r['sources'],strict=True)):
            ensure(z['clip']==p[k],'wrong side')
            cam=Feed(corpus/'camera'/p[k])
            times=[pkt.time for pkt in cam.ticks]
            if h:ensure(times==timeline,'timestamp drift')
            timeline=times
            mount=cam.ticks[0].camera
            cams.append(mount)
            lines=mount.project([[0,0,20],[0,0,30]])
            eyes.append(dict(clip=p[k],height=mount.height,angle=round(mount.pitch,2),
                      lines=[round(float(v),2) for v in lines[:,1]],result=stats[k]))
        matrix=[]
        for key,(u,v) in enumerate(zip(*events,strict=True)):
            ensure(all(u[s]==v[s] for s in ('track','sign','stop','start','x','event')),'different trips')
            stamp=float(u['stop'])
            sign=int(u['sign'])
            point=[float(u['x']),0,30 if sign>0 else 20]
            coords=[list(map(lambda x:round(float(x),1),m.project(point)[:2])) for m in cams]
            frame=bisect_left(timeline,stamp)
            ensure(0<=frame<r['count'],'time outside clip')
            matrix.append([frame,sign,int(bool(u['matched'])),int(bool(v['matched'])),*coords])
        for side in range(2):
            expected=eyes[side]['result']
            ensure(sum(e[2+side] for e in matrix)==expected['matched'] and len(matrix)==expected['true'],'unequal counts')
        parts.append(dict(id=p['id'],location=p['location'].upper(),start=r['fromFrame'],times=timeline,events=matrix,
                 eyes=eyes))
    export=dict(fps=FPS,total=record['frames'],hash=record['movie'],sync=sync,parts=parts)
    if not sync:
        testing=OUT/'siting'
        replay=read(testing/'check.json')
        ensure(replay['protocol']==digest(HERE/'selection-plan.md'),'installation plan')
        confirmed=replay['bridge']
        raw=testing/'bridge-choices.json'
        ensure(confirmed['sources'][raw.name]==digest(raw),'changed sightline evidence')
        checks=read(raw)
        for part in parts:
            choice=confirmed['sites'][part['id']]
            recorded=checks[part['eyes'][0]['clip']]
            ensure(recorded['rule']==choice['choice'],'different choice')
            trace=recorded['trace']
            ensure([r[1] for r in trace]==part['times'][:256],'different monitoring window')
            hits=[[i,int((s==1)!=entry)] for i,_,seq in trace for s,entry in seq]
            flag=choice['choice']['first']
            index=None if flag is None else part['times'].index(flag)
            ensure(index is None or 0<=index<256,'late choice')
            part['install']=dict(**choice,frame=index,hits=hits)
        export.update(survey=confirmed['totals'],additional=replay['confirm']['totals'])
        export['curb']=[]
        for area in ('confirm','curb'):
            proof=read(VISION.parent/'curb/evidence'/(area+'-stills.json'))
            album=WORK.parent/'curb/gallery'/(area+'.json')
            ensure(digest(album)==proof['hash'] and proof['area']==area,'width gallery')
            extra=read(album)
            ensure(extra['summary']==read(VISION.parent/'curb/evidence'/(area+'.json'))['summary'],'new poll results')
            export['curb'].append(extra)
    html=(HERE/'viewer.html').read_text(encoding='utf8')
    ensure(html.count('__PAIRS__')==1,'template marker')
    payload=json.dumps(export,separators=(',',':'),ensure_ascii=True,allow_nan=False).replace('<',r'\u003c')
    path=video.with_suffix('.html')
    path.write_text(html.replace('__PAIRS__',payload),encoding='utf8',newline='\n')
    to_json(work/'page.json',dict(video=digest(work/'video.json'),html=digest(path),template=digest(HERE/'viewer.html'),
        sync=sync,frames=record['frames'],sites=len(parts),events=sum(len(r['events']) for r in parts)))
    print(path,'prepared',sum(len(r['events']) for r in parts),'passages.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sync-test',action='store_true',help='Render the same Garden development recording on both sides')
    p.add_argument('--encoder',type=Path)
    q=p.parse_args()
    folder=WORK/('synchronization' if q.sync_test else 'media')
    folder.mkdir(exist_ok=True,parents=True)
    movie=(folder if q.sync_test else ROOT/'output')/(NAME+'.mp4')
    data,scenes=source(q.sync_test)
    if q.encoder:encode(q.encoder,movie,folder,data,scenes)
    page(movie,folder,data,scenes,q.sync_test)
