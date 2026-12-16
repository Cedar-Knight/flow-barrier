"""Check the in-game cinema against an independently verified road recording."""
import re
import json
import cv2
import numpy as np
from audit import EVID,digest,check,rows,write_csv

def resemblance(seen,original):
    # Compare registered low-frequency samples. The player uses a bilinear
    # rescale to preserve the original 16:9 image in a smaller rectangle.
    def reduce(pix):
        return cv2.resize(pix,(240,135),interpolation=cv2.INTER_AREA).astype(np.float32)
    a,b=reduce(seen),reduce(original)
    error=float(np.mean(np.abs(a-b)))
    flipped=float(np.mean(np.abs(a-b[::-1])))
    corr=float(np.corrcoef(a.ravel(),b.ravel())[0,1])
    check(np.isfinite(corr) and error<11 and corr>.94 and flipped>error+8,'Displayed footage mismatch')
    return dict(mae=round(error,3),inverted_mae=round(flipped,3),correlation=round(corr,5))

def inspect(folder,out,log,frames):
    lines=(folder/'scene.txt').read_text(encoding='utf-8-sig').splitlines()
    _,_,name,rate,n,orientation,tags=lines
    jumps=list(map(int,tags.split(',')))
    view=json.loads((folder/'maps.json').read_text())
    segments=view['comparison']['segments']
    shown=[int(k['segment']) for k in rows(EVID/'street'/name/'strip.csv')]
    check(orientation in ('along','opposite') and shown==(segments if orientation=='along' else segments[::-1]) and
          'Independent scene direction '+orientation in log,'Recorded comparison direction')
    n=int(n);rate=int(rate)
    check(name.isalnum() and 12<=rate<=60 and n>=rate*4,'Bad scene manifest')
    check('Clip replay OK count='+str(n)+' pause resume back' in log and
          'overview=True road=True' in log and 'Clip returned map=' in log,'Incomplete cinema input')
    events=list(rows(folder/'scene.csv'))
    check(len(events)==n and [int(r['index']) for r in events]==list(range(n)),'Missing cinema frame')
    stamp=frames[-1]['background_frame']
    check(all(r['game_frame']==stamp and r['detail']==r['whole']=='1' for r in events) and
          len({r['map'] for r in events})==1,'Map drift during film')
    elapsed=np.array([float(v['seconds']) for v in events])
    times=np.array([int(v['unity']) for v in events])
    check(np.isfinite(elapsed).all() and np.all(np.diff(elapsed)>0) and
          np.all(np.diff(times)>0) and times[rate]-times[rate-1]>=12,'Cinema clock and pause')
    fields=re.findall(r'Clip screen (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)',log)
    check(len(fields)==1,'Movie panel size')
    w,h,x,y,a,b=[int(k) for k in fields[0]]
    check(0<=x<x+a<=w and 0<=y<y+b<=h-80 and abs(b/a-9/16)<.002,'Movie aperture')
    cuts=json.loads((EVID/'film'/name/'highlight.json').read_text())
    proof=json.loads((EVID/'street'/name/'verification.json').read_text())
    video=EVID.parents[2]/'output/Tidal-City-Street.mp4'
    check(cuts['run']==name and cuts['decoded']==n and cuts['fps']==rate and
          digest(video)==cuts['video_sha256']==(folder/'scene-digest.txt').read_text().strip() and
          proof['mechanism_verified'] and proof['rail']['verified'],'Changed street evidence')
    visible=list(rows(EVID/'film'/name/'visibility.csv'))
    link={int(r['source_frame']):int(r['frame']) for r in rows(EVID/'film'/name/'frame_map.csv')}
    edges=[link[int(next(r['frame'] for r in visible if int(r['returning'])==leg and int(r['matched'])>=3))]
           for leg in (0,1)]
    check(jumps==[edges[0],link[int(cuts['linked_example']['first_frame'])],edges[1]] and
          0<jumps[0]<jumps[1]<jumps[2]<n and
          all(f'Verified chapter index={i} frame={v}' in log for i,v in enumerate(jumps)),'Chapter positions')
    samples=[]
    selected=[]
    witnesses=(5,n//4,n//2,3*n//4,n-2)
    cap=cv2.VideoCapture(str(video))
    try:
        check(cap.isOpened() and abs(cap.get(cv2.CAP_PROP_FPS)-rate)<.005,'Source clock')
        for k in range(n):
            check(cap.grab(),'Short movie')
            if k not in witnesses and k not in jumps:continue
            ok,img=cap.retrieve()
            def proof_frame(fn):
                still=cv2.imread(str(fn))
                check(ok and still is not None and img.shape==still.shape==(900,1600,3),'Missing rehearsal image')
                roi=still[round(y*900/h):round((y+b)*900/h),round(x*1600/w):round((x+a)*1600/w)]
                return dict(index=k,sha256=digest(fn),**resemblance(roi,img))
            if k in jumps:selected.append(proof_frame(folder/f'jump-{jumps.index(k)}.png'))
            if k in witnesses:samples.append(proof_frame(folder/f'scene-{k}.png'))
        check(not cap.grab() and len(samples)==5 and len(selected)==3,'Missing or extra footage')
    finally:cap.release()
    restored=None
    if folder.name!='cinema01':
        proof=re.findall(r'Map redrawn (\d+) (\d+) (\d+) (\d+) (\d+) ([\d.]+)',log)
        check(len(proof)==1,'Missing traffic view redraw')
        sim,paint,draws,rounds,uploads=map(int,proof[0][:5])
        upload_ms=float(proof[0][5])
        check(sim==int(stamp) and paint>0 and draws==int(frames[-1]['drawn']) and rounds>=1 and
              uploads==n+len(jumps) and 0<upload_ms<1000*elapsed[-1],'Changed view after playback')
        fn=folder/'restored-map.png'
        earlier=cv2.imread(str(folder/'view-5.png'))
        later=cv2.imread(str(fn))
        check(later is not None and earlier.shape==later.shape==(900,1600,3),'Missing restored view')
        diff=cv2.absdiff(earlier,later)
        mae=float(diff.mean())
        road_error=float(diff[225:640,350:1430].mean())
        check(mae<6 and road_error<6,'Map image changed')
        restored=dict(sim=sim,paint=paint,draws=draws,rounds=rounds,uploads=uploads,upload_ms=upload_ms,
                      original=digest(folder/'view-5.png'),returned=digest(fn),mae=round(mae,4),road_mae=round(road_error,4))
        camera=re.findall(r'World mask held (\d+) restored=(True|False) original=(-?\d+) current=(-?\d+)',log)
        if folder.name!='cinema02':
            check(len(camera)==1 and camera[0][1]=='True' and 0<=int(camera[0][0])<=uploads,
                  'World camera did not return')
            held,_,original,current=camera[0]
            check(int(held)==0 or original==current!='0','Camera mask mismatch')
            restored.update(masked_frames=int(held),world_restored=True,
                            original_mask=int(original),returned_mask=int(current))
        (out/'restored-map.png').write_bytes(fn.read_bytes())
    write_csv(out/'scene.csv',list(events[0]),(v.values() for v in events))
    return dict(run=name,orientation=orientation,video_sha256=cuts['video_sha256'],frames=n,rate=rate,stills=samples,
       game_frame=int(stamp),paused_frames=int(times[rate]-times[rate-1]),
       elapsed_s=round(float(elapsed[-1]),3),p95_s=round(float(np.percentile(np.diff(elapsed),95)),4),
       chapters=jumps,first_after_seek=selected,return_to_road=True,**({'redraw':restored} if restored else {}))
