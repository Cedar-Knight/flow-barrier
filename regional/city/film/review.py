"""Match every frame of a silent native street recording to the control ledger.

Time is the displayed tick, bounded by the published simulation state on
current rail recordings. Clock is sampled on the simulation thread. Screens and decoded video are cross-checked
after H.264 encoding. No generated traffic or post-render sensor annotations.
"""
from __future__ import annotations
import argparse
from collections import Counter
import csv
from pathlib import Path
import sys
import cv2
import numpy as np
CITY=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(CITY/'road'))
import prove as proof
sys.path.insert(0,str(CITY/'checks'))
import film_clock
from audit import check,rows,RUNS,EVID,to_json,write_csv,digest
if __package__:
    from . import visible
else:
    import visible

def sequence(folder,frames):
    events=list(rows(folder/'actions.csv'))
    detailed=bool(frames and 'heading' in frames[0])
    scans={int(r['tick']):r for r in rows(folder/'checks.csv')} if detailed else {}
    drop=int((folder/'street.txt').read_text().splitlines()[4])
    j=0
    state=0; name='BASE'; at=0; after=0; ret=False; sections=[]
    previous=None
    for idx,r in enumerate(frames):
        tick=float(r['time'])
        check(int(r['frame'])==idx and tick>=0 and int(r['unity'])==int(r['overlay']),'Stale or missing overlay')
        if previous:
            check(int(previous['unity'])<int(r['unity']) and float(previous['time'])<tick,'Frame order')
        while j<len(events) and int(events[j]['tick'])<=tick:
            v=events[j];j+=1
            name=v['action'];at=int(v['tick']);state=int(v['new'])
            if name=='DROP':after=at+drop
            if name=='RETURN_WITHDRAW':ret=True
        check((int(r['action_t']),r['action'],int(r['state']),bool(int(r['returning'])))==
              (at,name,state,ret),f'Misaligned screen state {idx}')
        display='DRAIN' if name in ('DROP','NO_SIGNAL') and tick>=after else name
        check(r['displayed']==display,f'Misaligned fault caption {idx}')
        if detailed:
            expected=-1 if state==0 else 1 if state==3 else 0
            check(int(r['heading'])==expected,f'Wrong lane guide on frame {idx}')
            stamp=int(r['read_at'])
            check(stamp==int(tick)//32*32,f'Stale road readback on frame {idx}')
            measurement=(0,0,0)
            if stamp>0:
                check(stamp in scans,'Missing road readback')
                s=scans[stamp]
                measurement=(int(s['physical'])+int(s['parked']),int(s['reservations']),int(s['pending'])+int(s['unknown']))
            check(tuple(int(r[k]) for k in ('bodies','units','unresolved'))==measurement,'Incorrect displayed count')
        u,v,x,y=[float(r[k]) for k in ('u0','v0','u1','v1')]
        close='pose' in r and visible.placement(r)
        if close:check(u<x,'Inverted street axis')
        else:check(.01<u<x<.99 and .1<min(v,y) and max(v,y)<.9,'Off-screen road or inverted guide')
        if idx==0 or any(r[k]!=previous[k] for k in ('displayed','state','returning')):
            sections.append(dict(frame=idx,tick=round(tick,3),event=display,returning=int(ret),state=state))
        previous=r
    check(frames and j==len(events),'Video cuts off the last action')
    return sections

def decode(movie,frames,fps,targets=None,samples=None):
    cap=cv2.VideoCapture(str(movie))
    check(cap.isOpened() and abs(cap.get(cv2.CAP_PROP_FPS)-fps)<.005,'Video clock')
    cnt=0
    refs={int(path.stem.split('-')[-1]):path for path in movie.parent.glob('live-*.png')}
    check(len(refs)>=2,'Missing native stills')
    tests=[]
    try:
        while True:
            ok,pix=cap.read()
            if not ok:break
            check(cnt<len(frames) and pix.shape==(900,1600,3),'Unexpected frame')
            # Test every frame at low spatial resolution, and all uncompressed
            # stills pixel by pixel. The HUD is intentionally in the picture.
            check(pix[::12,::12,1].std()>8,'Blank or unrendered scene')
            if targets is not None and frames[cnt]['stroke']=='MOVE':
                hits,contrast,warm=visible.optical(pix,targets[cnt])
                samples.append(dict(frame=cnt,tick=frames[cnt]['time'],pose=frames[cnt]['pose'],
                    returning=int(frames[cnt]['returning']),matched=hits,contrast=contrast,warmth=warm))
            if cnt in refs:
                raw=cv2.imread(str(refs[cnt]))
                check(raw is not None and raw.shape==pix.shape,'Missing lossless sample')
                mae=float(np.mean(cv2.absdiff(raw,pix)))
                check(mae<8,'Frame correspondence or orientation error')
                tests.append(dict(frame=cnt,name=refs[cnt].name,mae=round(mae,3),digest=digest(refs[cnt])))
            cnt+=1
    finally:
        cap.release()
    check(cnt==len(frames) and len(tests)==len(refs),'Short or extra encoded frames')
    return tests

def analyse(folder,out,partial=False):
    fps=int((folder/'film.txt').read_text(encoding='utf-8-sig').splitlines()[0])
    frames=list(rows(folder/'live.csv'))
    if (folder/'rail.txt').is_file():
        timings=film_clock.write(folder,out,frames)
        check(timings['passed'],'Unsynchronised presentation. See clock.json. Do not release the film.')
    sections=sequence(folder,frames)
    native=(folder/'survey.log').read_text(encoding='utf8')
    check(f'Recorded live images={len(frames)} fps={fps}' in native,'Unfinished encoder')
    movie=folder/'street.mp4'
    use_rail=(folder/'rail.txt').is_file()
    check(use_rail==('pose' in frames[0]),'Unverified rail film')
    cancelled=any(x['event']=='CANCEL_SAME_DIRECTION' for x in sections)
    if cancelled:
        check(not partial and use_rail and all(int(f['state'])<2 and float(f['pose'])==0 and
              f['stroke']!='MOVE' for f in frames),'Movement in cancelled capture')
    targets=visible.projected(folder,frames) if use_rail and not cancelled else None
    tests=[]
    video=decode(movie,frames,fps,targets,tests)
    clock=np.array([float(r['time']) for r in frames])
    lead=np.array([int(r['clock']) for r in frames])-clock
    steps=np.diff(clock)
    check(np.isfinite(steps).all() and np.min(steps)>0,'Non-contiguous video time')
    span=int((folder/'survey.txt').read_text().splitlines()[1])
    check(0<=clock[0]<100,'Invalid start')
    if not partial:check(span-100<=clock[-1]<=span,'Limited capture interval')
    else:check('INTERRUPTED' in native or 'finished=False' in native,'Partial label on a finished exchange')
    if cancelled:
        # A recording of a refusal cannot qualify as a crossing or a highlight.
        check(timings['motion']==0 and timings['frames']==len(frames) and
              sections[-1]['event']=='CANCEL_SAME_DIRECTION','Incomplete cancelled recording')
        summary=dict(name=folder.name,digest=digest(movie),frame_ledger=digest(folder/'live.csv'),
            clock=digest(out/'clock.json'),admitted=False,reason='Cancelled in the original direction',
            fps=fps,frames=len(frames),check_images=video,sections=sections)
        to_json(out/'cancelled.json',summary)
        proof.rows_out(out/'events.csv',sections)
        print(folder.name,'cancelled',len(frames),'frames,',len(video),'stills')
        return summary
    gallery=[]
    control=None if partial else proof.safety(folder,True)
    if control and control['opened'] and control['restored']:
        actors,cars=proof.traversals(folder,list(rows(folder/'strip.csv')),control)
        for car in cars:
            if not car['linked']:continue
            start,stop=clock.searchsorted([car['first'],car['last']],side='left')
            if stop<=start:continue
            gallery.append(dict(phase=car['phase'],identity=car['identity'],vehicle=car['vehicle'],
                first_tick=car['first'],last_tick=car['last'],first_frame=int(start),end_before=int(stop),
                first_s=round(start/fps,3),end_s=round(stop/fps,3),metres=car['signed_m']))
    summary=dict(name=folder.name,digest=digest(movie),frame_ledger=digest(folder/'live.csv'),
        verified_counters_and_arrows='heading' in frames[0],
        fps=fps,frames=len(frames),seconds=round(len(frames)/fps,3),
        begin=round(clock[0],3),last=round(clock[-1],3),planned_ticks=span,partial=partial,
        late_frames=int(np.count_nonzero(clock>span)),
        median_step=round(float(np.median(steps)),3),max_step=round(float(max(steps)),3),
        max_lead=round(float(max(lead)),3),min_lead=round(float(min(lead)),3),
        check_images=video,sections=sections,linked_lifetimes=dict(Counter(c['phase'] for c in gallery)))
    if use_rail:
        summary['rail']=visible.summary(folder,out,frames,tests,partial)
        summary['rail']['clock']=digest(out/'clock.json')
    to_json(out/('partial.json' if partial else 'film.json'),summary)
    proof.rows_out(out/'events.csv',sections)
    proof.rows_out(out/'vehicles.csv',gallery)
    print({k:v for k,v in summary.items() if k not in ('sections','check_images','digest','frame_ledger')})
    return summary

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('name')
    cli.add_argument('--partial',action='store_true',help='Inspect interrupted capture only. Cannot be used for the highlight.')
    args=cli.parse_args()
    check(args.name.isalnum(),'Run name')
    analyse(RUNS/args.name,EVID/'film'/args.name,args.partial)
