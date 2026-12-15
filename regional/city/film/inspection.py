"""A separate, permanently labelled reel for rejected static envelope tests.

This never writes the accepted showcase or its receipt. Every elementary
overlap episode must appear. The recorded images remain in source order.
"""
import argparse
from bisect import bisect_left
import json
import os
from pathlib import Path
import subprocess
import cv2
if __package__:
    from .highlight import RUNS,EVID,ROOT,FFMPEG,check,rows,write_csv,to_json,digest,plan,merge
else:
    from highlight import RUNS,EVID,ROOT,FFMPEG,check,rows,write_csv,to_json,digest,plan,merge

LABEL='rejected-static-envelope-v1'
MOVIE=ROOT/'output/Tidal-City-Inspection.mp4'

def eligible(proof,meta):
    check(not proof['mechanism_verified'] and not meta['partial'] and meta['verified_counters_and_arrows'],
          'Expected an audited rejection and full recording')
    rail=proof['rail']
    body=rail['body']
    check(not rail['verified'] and body['contacts']>0 and body['contact_while_advancing']==0 and
          rail['movement']['on_ticks']==832 and rail['movement']['missing_signal_motion']==0 and
          rail['unknown_ticks']==0,'Ineligible static test')
    check(proof['vehicles']['borrowed']['linked']>0 and proof['guard']['restored']>proof['guard']['opened']>0,
          'Missing independent use or restoration')
    light=meta['rail']['visibility']
    check(len(light)==2 and all(s['frames']>=60 and s['confirmed']*100>=65*s['frames'] for s in light),
          'No optical evidence for both directions')

def segments(timeline,windows,fps,hits):
    times=[float(r['time']) for r in timeline]
    check(times and all(x<y for x,y in zip(times,times[1:])),'Bad film clock')
    intervals=[]
    for hit in hits:
        t0,t1=int(hit['begin']),int(hit['end'])
        first=bisect_left(times,t0)
        stop=bisect_left(times,t1+1)
        check(0<=first<stop<=len(times) and t1-t0+1==int(hit['samples']) and int(hit['advancing'])==0,
              'Missing incident or contact in motion')
        intervals.append((first,stop))
    check(intervals,'No incident to display')
    extras=[(a-fps,b+fps,'flag') for a,b in intervals]
    combined=merge([(a,b,key) for a,b,key in windows]+extras,fps,len(times))
    source=[i for a,b,_ in combined for i in range(a,b)]
    flagged={k for a,b in intervals for k in range(a,b)}
    check(flagged<=set(source) and len(source)==len(set(source)),'Incomplete incident reel')
    return combined,source,flagged

def ribbon(intervals):
    # All clips have the warning. The short signal turns bright red only
    # at frame times with a recorded nonpositive clearance sample.
    condition='+'.join(f'between(n,{a},{b-1})' for a,b in intervals)
    return ','.join((
        'drawbox=x=1096:y=30:w=480:h=92:color=0x1D2830:t=fill',
        'drawbox=x=1096:y=30:w=8:h=92:color=0xF5AD58:t=fill',
        "drawtext=fontfile=msyhbd.ttc:text='试验未通过    静止护栏包络重叠':x=1124:y=44:fontsize=24:fontcolor=0xFFCA87",
        "drawtext=fontfile=msyh.ttc:text='红条标出重叠帧    ·    本片不用于证明交通收益':x=1124:y=85:fontsize=18:fontcolor=0xE4EEF2",
        f"drawbox=x=1096:y=122:w=480:h=9:color=0xED3B34:t=fill:enable='{condition}'",
        f"drawbox=x=1096:y=122:w=480:h=9:color=0x354953:t=fill:enable='not({condition})'"))

def runs(numbers):
    pairs=[]
    for n in sorted(numbers):
        if pairs and pairs[-1][1]==n:pairs[-1][1]+=1
        else:pairs.append([n,n+1])
    return pairs

def check_frame(x,y,red):
    check(y.shape==x.shape==(900,1600,3),'Unexpected size')
    sub=(slice(16,144),slice(1080,1592))
    e=(cv2.norm(x,y,cv2.NORM_L1)-cv2.norm(x[sub],y[sub],cv2.NORM_L1))/(x.size-x[sub].size)
    check(e<6,'Source changed outside the caution caption')
    trim=y[60:100,1099:1102].mean(axis=(0,1))
    stripe=y[125:129,1110:1550].mean(axis=(0,1))
    check(trim[2]>200 and trim[2]-trim[0]>95 and (y[41:77,1122:1568,2]>190).sum()>700 and
          (y[78:111,1122:1568,2]>180).sum()>300,'Missing rejection notice')
    check((stripe[2]-stripe[0]>100 and stripe[2]>190) if red else stripe[2]<100,'Wrong flag time')
    return e

def verify(original,video,fps,source,flagged):
    a=cv2.VideoCapture(str(original));b=cv2.VideoCapture(str(video))
    errors=[]
    try:
        check(all(v.isOpened() and abs(v.get(cv2.CAP_PROP_FPS)-fps)<.005 for v in (a,b)),'Source rate')
        at=0
        for n in source:
            while at<n:
                check(a.grab(),'Truncated original')
                at+=1
            good,x=a.read()
            shown,y=b.read()
            check(at==n and good and shown,'Frame missing or reordered')
            check(abs(b.get(cv2.CAP_PROP_POS_MSEC)-len(errors)*1000/fps)<.2,'Nonuniform output clock')
            errors.append(check_frame(x,y,n in flagged))
            at+=1
        check(not b.grab(),'Extra video frames')
    finally:
        a.release()
        b.release()
    return max(errors)

def encode(raw,temp,windows,source,flagged,fps):
    font=Path(os.environ['WINDIR'])/'Fonts'
    check(all((font/v).is_file() for v in ('msyhbd.ttc','msyh.ttc')),'Chinese font unavailable')
    select='+'.join(f'between(n,{a},{b-1})' for a,b,_ in windows)
    check(source==[j for lo,hi,_ in windows for j in range(lo,hi)] and all(x<y for x,y in zip(source,source[1:]))
          and flagged<=set(source),'Invalid clip index')
    red=runs(i for i,k in enumerate(source) if k in flagged)
    check(red and not temp.exists(),'Missing rejection or stale intermediate')
    filters=f"select='{select}',settb=expr=1/{fps},setpts=N,"+ribbon(red)
    args=[str(FFMPEG),'-nostdin','-n','-v','error','-i',str(raw.resolve()),'-vf',filters,
          '-an','-frames:v',str(len(source)),'-fps_mode','cfr','-r',str(fps),'-c:v','libx264','-threads','3','-pix_fmt','yuv420p','-crf','16','-movflags','+faststart',str(temp.resolve())]
    subprocess.run(args,cwd=font,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return verify(raw,temp,fps,source,flagged)

def export(name):
    check(name.isalnum(),'Run identifier')
    folder=RUNS/name
    out=EVID/'film'/name
    street=EVID/'street'/name
    original=folder/'street.mp4'
    meta=json.loads((out/'film.json').read_text())
    proof=json.loads((street/'verification.json').read_text())
    audit=json.loads((street/'audit.json').read_text())
    eligible(proof,meta)
    check(meta['name']==name and meta['digest']==digest(original) and meta['frame_ledger']==digest(folder/'live.csv')
        and audit['files']['actions.csv']==digest(folder/'actions.csv') and
        meta['rail']['clock']==digest(out/'clock.json') and
        json.loads((out/'clock.json').read_text())['passed'] and
        meta['rail']['ledger']==digest(folder/'rail.csv')==proof['rail']['files']['rail.csv'] and
        meta['rail']['projections']==digest(folder/'tabs.csv'),'Changed underlying trial')
    timeline=list(rows(folder/'live.csv'))
    fps=meta['fps']
    windows,example=plan(folder,meta,list(rows(out/'vehicles.csv')),proof['guard'],timeline)
    hits=list(rows(street/'rail_contacts.csv'))
    check(sum(int(v['samples']) for v in hits)==proof['rail']['body']['contacts'],'Incomplete projected episodes')
    windows,source,red=segments(timeline,windows,fps,hits)
    temp=MOVIE.with_suffix('.checking.mp4')
    check(not temp.exists(),'Unverified earlier intermediate')
    try:
        worst=encode(original,temp,windows,source,red,fps)
        write_csv(out/'inspection_frames.csv','frame source_frame tick state displayed flag',
              ([j,i,timeline[i]['time'],timeline[i]['state'],timeline[i]['displayed'],int(i in red)] for j,i in enumerate(source)))
        record=dict(run=name,purpose=LABEL,source_sha256=meta['digest'],video_sha256=digest(temp),
                    index=digest(out/'inspection_frames.csv'),proof=digest(street/'verification.json'),
                    fps=fps,decoded=len(source),episodes=len(hits),frames_with_flag=len(red),
                    seconds=round(len(source)/fps,3),max_unlabelled_area_error=round(worst,5),linked_example=example,
                    explanation='Static envelope overlap in a rejected trial. Every frame carries the notice. No efficacy claim.')
        to_json(out/'inspection.json',record)
        os.replace(temp,MOVIE)
        print(record)
    finally:
        if temp.exists():temp.unlink()

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('name')
    export(cli.parse_args().name)
