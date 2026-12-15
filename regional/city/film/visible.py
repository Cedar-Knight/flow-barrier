"""Check the native renderer against the published joints and optical references."""
from collections import defaultdict
import numpy as np
from audit import check,rows,digest,write_csv

def placement(f):
    blend=float(f['zoom']);x=float(f['focus_x']);y=float(f['focus_y'])
    check(0<=blend<=1 and .01<x<.99 and .04<y<.96,'Off-screen subject')
    check(int(f['guides'])==int(blend<=.001),'Guide obscures shot')
    check(0<=float(f['residual'])<.001 and 7<=int(f['joint'])<=64,'Rendered joint misaligned')
    if f['stroke']=='MOVE':check(blend>.98 and .15<x<.85 and .15<y<.85,'No close-up during motion')
    return blend>.001

def verify_poses(frames,positions):
    count=[0,0]
    residual=0;worst=0
    recorded=-1
    for f in frames:
        tick=float(f['time']);pose=float(f['pose']);mark=int(f['newest'])
        check(recorded<=mark<len(positions) and 0<=pose<=416,'Bad publication clock')
        recorded=mark
        check(tick<=len(positions)-1,'Transfer after observation')
        expected=float(np.interp(tick,[int(tick),int(tick)+1],
            [positions[int(tick)],positions[min(int(tick)+1,len(positions)-1)]]))
        error=abs(pose-expected)
        check(error<.001,'Stale or advanced pose')
        worst=max(worst,error)
        state=int(f['state']);back=int(f['returning'])
        if state in (0,3):check(pose==416*(state==3),'Moving or unlocked on an open road')
        inside=0<pose<416
        if inside:
            check(state==(2 if back else 1),'Rail moving on flipped lanes')
            reason='MOVE' if f['displayed'] in ('CLEAR_WAIT','REARM') and tick-int(f['action_t'])>416 else 'HOLD'
        else:reason='CLOSED' if state in (1,2) else ('LOAN' if state==3 else 'BASE')
        check(f['stroke']==reason,'Incorrect rendered movement state')
        if reason=='MOVE':count[back]+=1
        residual=max(residual,float(f['residual']))
        placement(f)
    return dict(moving_frames=count,maximum_phase_error=round(worst,6),end_residual_mm=round(residual*1000,5))

def projected(folder,frames):
    raw=np.loadtxt(folder/'tabs.csv',skiprows=1,delimiter=',')
    check(raw.shape==(len(frames)*9,6) and np.isfinite(raw).all(),'Missing tab projections')
    raw=raw.reshape(len(frames),9,6)
    check(np.all(raw[:,:,0]==np.arange(len(frames))[:,None]),'Wrong projection time')
    check(np.all(raw[:,:,1]==np.array([int(f['joint']) for f in frames])[:,None]+np.arange(-4,5)),
          'Reference joint mismatch')
    return raw[:,:,2:].reshape(len(frames),9,2,2)

def optical(image,xy):
    # Sample three points on each 0.8 m reflective strip. Independently check
    # orange / ivory order and contrast in the decoded view at the logged pins.
    height,width=image.shape[:2]
    centres=(xy*[1,-1]+[0,1])*[width,height]-.5
    d=centres[:,1]-centres[:,0]
    samples=centres[:,:,None,:]+d[:,None,None,:]*np.array([-.20,0,.20])[None,None,:,None]
    pts=np.rint(samples).astype(int)
    check((pts>=0).all() and (pts[:,:,:,0]<width).all() and (pts[:,:,:,1]<height).all(),'Missing tabs')
    bgr=np.median(image[pts[:,:,:,1],pts[:,:,:,0]],axis=2)
    orange,white=bgr[:,0],bgr[:,1]
    hit=(orange[:,2]>104)&(orange[:,2]-orange[:,0]>38)&(white[:,0]-orange[:,0]>24)&(white[:,2]>100)
    return int(hit.sum()),float(np.median(white[:,0]-orange[:,0])),float(np.median(orange[:,2]-orange[:,0]))

def movement_test(frames,observations,partial=False):
    groups=defaultdict(list)
    for obs in observations:groups[obs['returning']].append(obs['matched'])
    hits=[]
    for back in (0,1):
        n=sum(f['stroke']=='MOVE' and int(f['returning'])==back for f in frames)
        check(len(groups[back])==n,'Missing optical samples during movement')
        good=sum(q>=3 for q in groups[back])
        if not partial:
            check(n>=60 and good/n>=.65,'Insufficient optical evidence on transfer '+str(back))
        hits.append(dict(frames=n,confirmed=good,confirmed_pct=round(100*good/n,2) if n else None))
    return hits

def summary(folder,out,frames,observations,partial):
    with (folder/'rail.csv').open() as stream:
        import csv
        positions=[0]+[int(q['after']) for q in csv.DictReader(stream)]
    result=verify_poses(frames,positions)
    if observations:
        write_csv(out/'visibility.csv',list(observations[0]),(list(x.values()) for x in observations))
    result.update(visibility=movement_test(frames,observations,partial),
                  ledger=digest(folder/'rail.csv'),projections=digest(folder/'tabs.csv'),
                  rule='At least 3 of 9 orange / ivory pairs on 65% of movement frames in each direction, 60 frames minimum.')
    return result
