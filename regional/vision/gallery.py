"""Read-only, inspectable overlay of each held-out exposure and both event streams.

The player links image boxes to their evaluation records. Its previews are
never passed back through the detector and no UI actions change the score.
"""
from __future__ import annotations
import argparse
from bisect import bisect_left
from collections import defaultdict
import gzip
import csv
import json
from pathlib import Path
import re
import subprocess
import numpy as np
from describe import HERE,WORK,read,rows,digest,check,verify_locked,DAYS,plan
from frames import Feed
from boxes import correspond
from records import to_json

OUT=HERE.parents[1]/'output'
LAB=WORK/'held-view'
MOVIE=OUT/'Tidal-Camera-Lab.mp4'
PAGE=MOVIE.with_suffix('.html')
FPS=24
TAG='units02-holdout'


def get_clips():
    lock=verify_locked()
    scenes=plan()
    return [scenes[k] for k in lock['keys']]


def encode(exe):
    """One 640 x 360 RGB image per exposure, no interpolated frames."""
    check(not MOVIE.exists(),'video already exported')
    LAB.mkdir(exist_ok=True,parents=True)
    meta=LAB/'chapters.txt'
    base=0;lines=[';FFMETADATA1','title=Tidal Sight | Held-out camera exposures']
    exports=[]
    inputs=[]
    for s in get_clips():
        key=s['key'];n=int(s['count'])
        src=WORK/'corpus/camera'/key/'rgb.raw'
        original=read(WORK/'corpus/score'/key/'summary.json')
        check(original['frames']==n and digest(src)==original['sha_rgb'],'RGB byte drift')
        inputs.append(src)
        lines.extend(['[CHAPTER]','TIMEBASE=1/24',f'START={base}',f'END={base+n}',
                      'title='+DAYS[s['city']]+' / '+key])
        exports.append(dict(key=key,first=base,frames=n,source=original['sha_rgb']))
        base+=n
    meta.write_text('\n'.join(lines)+'\n',encoding='ascii',newline='\n')
    ff=[str(exe),'-hide_banner','-v','error','-xerror','-nostdin','-threads','2']
    cmd=ff+['-n','-f','rawvideo','-video_size','640x360','-pixel_format','rgb24','-framerate',str(FPS),
          '-i','pipe:0','-f','ffmetadata','-i',str(meta),'-map','0:v:0','-map_metadata','1','-map_chapters','1',
          '-an','-vf','vflip','-fps_mode:v','passthrough','-enc_time_base:v','1:24','-c:v','libx264','-threads','3',
          '-g','48','-crf','14','-preset','fast','-pix_fmt','yuv420p','-movflags','+faststart',str(MOVIE)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        for p in inputs:
            with p.open('rb') as f:
                for block in iter(lambda:f.read(1024*1024*2),b''):proc.stdin.write(block)
            print('Encoded',p.parent.name,flush=True)
        proc.stdin.close()
        check(proc.wait()==0,'encoder failed')
    scan=subprocess.check_output(ff+['-i',str(MOVIE),'-map','0:v:0','-progress','pipe:1',
                                        '-nostats','-f','null','-'],text=True)
    images=int(re.findall(r'^frame=(\d+)',scan,re.M)[-1])
    check('progress=end' in scan and images==base,'exposure length')
    chapters=subprocess.check_output(ff+['-i',str(MOVIE),'-f','ffmetadata','pipe:1'],text=True)
    check(chapters.count('[CHAPTER]')==len(inputs) and all(' / '+r['key'] in chapters for r in exports),'chapters')
    summary=dict(fps=FPS,frames=base,clips=exports,file=MOVIE.name,encoded=digest(MOVIE))
    to_json(LAB/'video.json',summary)
    print(MOVIE,base,'decoded',summary['encoded'])


def events(k,times,gt,est):
    # Add the projected second-line point only as an offline viewer overlay.
    # The stored event stops are in the road plane, not the roof of the car.
    items=[]
    def loc(time):
        return min(len(times)-1,bisect_left(times,float(time)))
    for r in gt:
        if r['key']!=k:continue
        kind='hit' if r['matched'] else 'miss'
        items.append([loc(r['stop']),kind,int(r['sign']),round(float(r['x']),1),
                      int(r['occluded']=='True'),int(r['articulated']=='True'),int(r['large']=='True')])
    for r in est:
        if r['key']==k and not r['matched']:
            items.append([loc(r['released']),'false',int(r['sign']),round(float(r['x']),1),0,0,0])
    return sorted(items)


def clip(x,k,gt,est,brief,cache,watch,loss):
    origin=WORK/'corpus/score'/k
    feed=Feed(WORK/'corpus/camera'/k)
    points=[v.time for v in feed.ticks]
    check(len(points)==x['frames'] and read(origin/'summary.json')['sha_rgb']==x['source'],'old reference')
    name=WORK/'predictions'/TAG/(k+'.npz')
    check(digest(name)==cache[k]['output'],'prediction drift')
    truth=[[] for _ in points];raw=[[] for _ in points]
    with gzip.open(origin/'bodies.csv.gz','rt',encoding='utf8',newline='') as stream:
        for r in csv.DictReader(stream):
            i=int(r['frame'])
            if r['keep']=='1':
                truth[i].append([int(r[t]) for t in ('x0','y0','x1','y1','role','occluded')])
    with np.load(name) as px:
        check(np.array_equal(px['times'],points),'prediction timestamps')
        boxes=px['boxes'];offsets=px['offsets']
        nhit=0
        for i,(a,b) in enumerate(zip(offsets[:-1],offsets[1:])):
            candidates=boxes[a:b]
            targets=np.asarray(truth[i],dtype=float)
            if not len(targets):targets=targets.reshape(0,6)
            matches=correspond(candidates,targets)
            for box,j in zip(candidates,matches,strict=True):
                if box[4]<.3:continue
                coords=[round(float(q),1) for q in box[:4]]
                raw[i].append([*coords,round(float(box[4])*100),int(j)])
                nhit+=int(j>=0)
    crosses=events(k,points,gt,est)
    for rec in crosses:
        i,_,sign,lateral=rec[:4]
        cam=feed.ticks[i].camera
        u,v=cam.project([[lateral,0,30 if sign==1 else 20]])[0,:2]
        rec.extend([round(u,2),round(v,2)])
    metrics=brief['summary'];images=brief['detection']
    check(watch['predictions']==cache[k]['output'] and int(watch['pairs'])==metrics['predicted']
          and loss['events']==metrics['true'],'sightline evidence')
    first=points.index(float(watch['first_12'])) if watch['first_12'] else None
    guard=dict(near=int(watch['near']),far=int(watch['far']),first=first,review=watch['review'],
               lost=round(loss['far']['scene_loss'],5),hidden=loss['far']['zero_pixels'])
    check((sum(map(len,truth)),sum(map(len,raw)),nhit)==(images['ground'],images['predicted'],images['tp']),
          'visible box threshold mismatch')
    check([sum(r[1]==p for r in crosses) for p in ('hit','miss','false')]==
          [metrics[z] for z in ('matched','missed','false')],'passage count mismatch')
    captures=list(rows(origin/'audit.csv'))
    ticks=[[round(pkt.time,2),round(pkt.camera.offset,2),int(a['day']),round(float(a['rain']),2),
            round(float(a['fog']),2)] for pkt,a in zip(feed.ticks,captures,strict=True)]
    cam=feed.ticks[0].camera
    gates=cam.project([[0,0,20],[0,0,30]])[:,1].tolist()
    check(0<gates[1]<gates[0]<360,'gates outside frame')
    return dict(key=k,guard=guard,name=DAYS[plan()[k]['city']],start=x['first'],n=x['frames'],ticks=ticks,events=crosses,
                gates=[round(u,2) for u in gates],height=cam.height,pitch=cam.pitch,near=round(cam.near(),2),
                model=raw,reference=truth,stats={k:metrics[k] for k in ('true','matched','false','missed','f1','volume_wape')})


def attach_polls(data):
    folder=HERE.parent/'sight/shadow'
    proof=read(folder/'check.json')
    check(proof['files']['polls.csv']==digest(folder/'polls.csv'),'decision replay changed')
    improved=read(folder/'alternatives.json')
    check(improved['files']['alternatives.csv']==digest(folder/'alternatives.csv'),'motion test changed')
    other={(r['clip'],int(r['t'])):r for r in rows(folder/'alternatives.csv') if not r['clip'].startswith('garden')}
    scenes={s['key']:s for s in data}
    stats=dict.fromkeys(('quiet','extra','missed','correct','wrong'),0)
    for s in data:s['votes']=[]
    for row in rows(folder/'polls.csv'):
        s=scenes[row['clip']]
        u,f,t,a,b,r=[int(row[z]) for z in ('usable','frame','t','proposed','reference','review')]
        check(u==1 and a in (1,2,3) and b in (1,2,3),'invalid poll')
        check(s['ticks'][f][0]==round(float(row['received']),2) and t==(len(s['votes'])+1)*128
              and float(row['received'])<=t and (f==s['n']-1 or s['ticks'][f+1][0]>=t),'clock')
        kind=(('quiet' if a==2 else 'extra') if b==2 else
              ('missed' if a==2 else 'correct' if a==b else 'wrong'))
        stats[kind]+=1
        alt=other.pop((row['clip'],t))
        check((int(alt['frame']),int(alt['base']),int(alt['ref']))==(f,a,b),'different polls')
        stock=[float(alt[v+'_'+d]) for v in ('base','slow','ref') for d in ('f','b')]
        s['votes'].append([f,t,a,b,kind,r,int(alt['slow']),stock])
    check(not other and improved['prior_test']['changes']==sum(
        v[2]!=v[6] for s in data for v in s['votes']),'motion changes')
    stats['post']=improved['prior_test']
    check(all(s['votes'] and s['votes'][-1][1]+128>s['ticks'][-1][0] for s in data),'poll coverage')
    check(all(proof['all']['actual'][k]==n for k,n in stats.items() if k!='post') and
          sum(n for k,n in stats.items() if k!='post')==proof['all']['polls'],'replay totals')
    return stats


def page():
    media=read(LAB/'video.json')
    check(media['encoded']==digest(MOVIE) and media['fps']==FPS,'player video')
    check([x['key'] for x in media['clips']]==[r['key'] for r in get_clips()],'wrong scenes')
    root=WORK/'evaluation'/TAG
    scored=read(root/'metrics.json')
    check(digest(root/'metrics.json')==read(HERE/'evidence/audit.json')['checks'][TAG]['sha256'],'review required')
    predictions=WORK/'predictions'/TAG/'run.json'
    check(scored['outputs']==digest(predictions),'prediction manifest')
    cache={r['key']:r for r in read(predictions)['captures']}
    gt=list(rows(root/'reference.csv'));est=list(rows(root/'estimates.csv'))
    data=[]
    alerts={r['clip']:r for r in rows(HERE/'evidence/watch-city.csv')}
    support=read(HERE/'evidence/line_visibility.json')['key']
    for x in media['clips']:
        k=x['key']
        data.append(clip(x,k,gt,est,scored['sequences'][k],cache,alerts[k],support[k]))
    export=dict(fps=FPS,n=media['frames'],scenes=data,shadow=attach_polls(data))
    template=(HERE/'gallery.html').read_text(encoding='utf8')
    check(template.count('__JOURNAL__')==1,'viewer template changed')
    payload=json.dumps(export,ensure_ascii=True,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    PAGE.write_text(template.replace('__JOURNAL__',payload),encoding='utf8',newline='\n')
    to_json(LAB/'gallery.json',dict(media=digest(LAB/'video.json'),performance=digest(root/'metrics.json'),
        html=digest(PAGE),votes=export['shadow'],frames=media['frames'],clips=len(data),events=sum(len(r['events']) for r in data)))
    print(PAGE,media['frames'],'exposures',len(gt),'actual',len(est),'estimated')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--encoder')
    p.add_argument('--page',action='store_true')
    a=p.parse_args()
    if a.encoder:encode(a.encoder)
    if a.page:page()
