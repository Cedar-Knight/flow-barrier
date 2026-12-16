"""Reconstruct a closed transfer from integer state, body projections and pins.

This evaluates a simulator envelope. It cannot certify physical hardware,
wheel loads or continuous-time collision protection.
"""
from collections import defaultdict
from pathlib import Path
import numpy as np
import terminals
from audit import check,rows,write_csv,to_json,digest

STEPS=416
N=136
R=.12
VETO=('physical','parked','current','reservations','unknown','pending')
LABELS=('tick','state','returning','armed','entered','before','after','due','scan','units','signal',
        *VETO,'swept_live','swept_parked','boxes','contacts')

def profile(folder):
    marker=(folder/'rail.txt').read_text().strip()
    options={'surveyed-v1':4,'inset-v2':5,'centre-v3':6,'bow-v4':6}
    check(marker in options,'Unknown stroke')
    if marker in ('centre-v3','bow-v4'):check((folder/'end-guard.txt').is_file(),'Missing approach guard')
    return options[marker]

def offset():
    return .30*(1-np.cos(np.pi*np.arange(-136,138,2)/21))

def abscissas(z):
    dx=np.sqrt(4-np.diff(z,axis=-1)**2)
    right=np.cumsum(dx[...,N//2:],axis=-1)
    return np.concatenate([-right[...,::-1],np.zeros_like(z[...,:1]),right],axis=-1)

def geometry(points,strip,shift=4,bow=False):
    check(shift in (4,5,6),'Unknown geometry')
    setback=shift-1.5
    check(points.shape==(STEPS+1,N+1,3) and np.isfinite(points).all(),'Bad pin data')
    west=int(strip[0]['slot'])==6
    sign=-1 if west else 1
    sections=[35778,5620,35006,2739]
    if west:sections.reverse()
    check([int(s['segment']) for s in strip]==sections and
          all(int(s['slot'])==(6 if west else 7) and int(s['positive'])==int(west) for s in strip),'Unsurveyed strip')
    if west:
        check(shift==5,'Unsupported west profile')
        points=points*[-1,1,-1]
    x,y,z=points.transpose(2,0,1)
    first=sign*float(strip[0]['ax' if west else 'bx'])
    last=sign*float(strip[-1]['bx' if west else 'ax'])
    cx=(first+last)/2
    cz=sign*float(strip[0]['az' if west else 'bz'])-setback
    check(max(abs(sign*float(s[k])-cz-setback) for s in strip for k in ('az','bz'))<.001,'Curved baseline')
    check(abs(cz+sign*320.3123-4.5+setback)<.001,'Wrong carriageway')
    check(abs(last-first-328)<.02,'Unexpected apron')
    check(np.max(np.abs(x+x[:,::-1]-2*cx))<.0004 and np.all(np.diff(x,axis=1)>0),'Chain not centred')
    check(not bow or (shift==6 and not west),'Unsurveyed curvature')
    home=offset() if bow else np.zeros(N+1)
    check(np.max(np.abs(x[0]-cx-abscissas(home)))<.0003,'Anchor spacing')
    check(np.max(np.abs(z[0]-cz-home))<.0003 and np.max(np.abs(z[-1]-cz-shift))<.0003,'Shift envelope')
    check(np.max(np.abs(z-z[:,::-1]))<.0003 and np.min(np.diff(z,axis=0))>=-.0002,'Unexpected reversal')
    check(np.max(abs(y-286))<2 and np.max(np.abs(np.diff(y,axis=1)))<.04,'Height error')
    # Reconstruct the stock demo's delayed endpoint profile independently.
    q=np.arange(STEPS+1)[:,None]/STEPS
    s=1-np.abs(np.linspace(-1,1,N+1))
    def smooth(v):
        v=np.clip(v,0.,1.)
        return v**3*(10-15*v+6*v**2)
    phase=.585*(s+s*s-s**3)
    ideal=cz+home+(shift-home)*(.92*smooth((q-phase)/.415)+.08*smooth(q))
    check(np.max(abs(z-ideal))<.0003,'Profile not reproduced')
    dx,dy,dz=np.diff(points,axis=1).transpose(2,0,1)
    planar=np.max(np.abs(np.hypot(dx,dz)-2))
    full=np.max(np.abs(np.sqrt(dx**2+dy**2+dz**2)-2))
    turn=np.max(abs(np.degrees(np.diff(np.arctan2(dz,dx),axis=1))))
    travel=np.max(np.linalg.norm(np.diff(points,axis=0),axis=2))
    check(planar<.00025 and full<.001 and turn<10 and travel<.09,'Unstable pins')
    return dict(links=N,step_count=STEPS,span_m=272,apron_m=round((last-first-272)/2,4),
        shift_m=shift,screen_radius_m=R,max_plan_error_mm=round(float(planar)*1000,4),max_xyz_error_mm=round(float(full)*1000,4),
        max_articulation_deg=round(float(turn),5),max_step_m=round(float(travel),6),
        end_lead_m=round(float(z[STEPS//2,0]-z[STEPS//2,N//2]),4))

def knots(folder,strip):
    raw=np.loadtxt(folder/'pins.csv',skiprows=1,delimiter=',')
    check(raw.shape==((STEPS+1)*(N+1),5),'Missing knot rows')
    raw=raw.reshape((STEPS+1,N+1,5))
    check(np.all(raw[:,:,0]==np.arange(STEPS+1)[:,None]) and np.all(raw[:,:,1]==np.arange(N+1)),'Pins out of order')
    check((int(strip[0]['slot'])==6)==(folder/'reverse.txt').is_file(),'Rotation flag changed')
    bow=(folder/'rail.txt').read_text().strip()=='bow-v4'
    return geometry(raw[:,:,2:],strip,profile(folder),bow),raw[:,:,2:]

def timing(ledger,protected,scheduled,events,partial=False):
    # Validate independently of the guard's own 'due' and 'armed' fields.
    stage=0;back=False;first=False;since=0;step=0
    changes=[[],[]];refused=[];extra=0;segments=[]
    for t,r in enumerate(ledger,1):
        check(t==r['tick'] and min(r.values())>=0,'Rail clock or negative value')
        check(all(r[k] in (0,1) for k in ('signal','armed','scan','returning','due')),'Non-binary readback')
        goal=0 if back else STEPS
        due=first and stage==(2 if back else 1) and t>since+416 and step!=goal
        schedule=t%32==0
        gate=stage in (1,2)
        check((stage,int(back),int(first),since,step,int(due),int(schedule or due))==
            tuple(r[k] for k in ('state','returning','armed','entered','before','due','scan')),f'Rail state at {t}')
        check((r['units']>0)==bool(r['scan']),'Rail path pool')
        check(r['physical']>=r['swept_live'] and r['parked']>=r['swept_parked'],'Swept area ignored')
        check((t in protected)==gate and (t in scheduled)==schedule,'Missing complementary sample')
        if gate:
            ref=protected[t]
            check(all(r[k]==int(ref[k]) for k in ('armed','state','returning','signal',*VETO)),'Protected rail mismatch')
        if schedule:
            s=scheduled[t]
            check(all(r[k]==int(s[k]) for k in ('state','returning','units',*VETO)) and
                int(s['available'])==r['signal'],'Rail scan mismatch')
        if due and not schedule:extra+=1
        ok=r['signal']==1 and not any(r[k] for k in (*VETO,'swept_live','swept_parked','contacts'))
        if due and ok:
            step+=-1 if back else 1
            changes[int(back)].append(t)
            if not segments or segments[-1][1]+1!=t:
                segments.append([t,t,r['before'],step])
            else:segments[-1][1],segments[-1][3]=t,step
        if due and not ok:refused.append(t)
        check(r['after']==step and 0<=step<=STEPS,'Motion without clearance or wrong displacement')
        if stage==3:check(step==STEPS,'Unlatched while borrowed')
        if stage==0:check(step==0,'Unlatched before or after loan')
        for e in events.get(t,()):
            kind=e['action']
            if kind=='RETURN_WITHDRAW':back=True
            if kind in ('CLEAR_WAIT','REARM'):
                first=True;since=t
            if kind in ('PROTECTED_HOLD','OPEN','RESTORED'):first=False
            if kind=='INVERT_CLOSED':
                check(step==goal and ok,'Inversion away from the end stop')
            stage=int(e['new'])
            if int(e['old'])!=stage:since=t
            if kind in ('RESTORED','OPEN'):check(step==goal and ok,'Opening before latch')
    if partial:
        check(stage!=0 and step==len(changes[0])-len(changes[1]),'Unexpected partial rail state')
        return dict(extra_path_scans=extra,stopped_due=refused,spans=segments,final_step=step,end_state=stage,
            forward_ticks=len(changes[0]),backward_ticks=len(changes[1]),on_ticks=sum(len(v) for v in changes),
            missing_signal_motion=0)
    check(stage==0 and step==0 and [len(s) for s in changes]==[STEPS,STEPS],'Incomplete rail cycle')
    return dict(extra_path_scans=extra,stopped_due=refused,spans=segments,
        forward=[changes[0][0],changes[0][-1]],backward=[changes[1][0],changes[1][-1]],
        on_ticks=sum(len(v) for v in changes),missing_signal_motion=0)

def arc_margin(x,z,dx,dz,xp,zp):
    # Keep both joints of every intersected link. Outside the projected
    # span, the last joint still screens the roller.
    edge=np.float32(x)
    left=np.maximum(0,np.searchsorted(xp,np.float32(edge-np.float32(dx)-np.float32(R)),'left')-1)
    right=np.minimum(len(xp)-1,np.searchsorted(xp,np.float32(edge+np.float32(dx)+np.float32(R)),'right'))
    check((left<=right).all(),'Negative joint span')
    lo=zp[left]
    hi=lo.copy()
    for k in range(1,int((right-left).max(initial=0))+1):
        p=zp[np.minimum(left+k,right)]
        np.minimum(lo,p,out=lo)
        np.maximum(hi,p,out=hi)
    return np.maximum(lo-z,z-hi)-dz-R

def exposure(samples,ledger,points,episodes=None,shift=4):
    check(shift in (4,5,6),'Unknown exposure')
    check(samples.ndim==2 and samples.shape[1]==8 and len(samples)>0 and np.isfinite(samples).all(),'Body projections')
    tick,key,phase,x,z,dx,dz,gap=samples.T
    idx=tick.astype(np.int64)-1
    check((idx>=0).all() and (idx<len(ledger)).all() and np.array_equal(idx+1,tick),'Body coverage')
    check(np.all(np.diff(idx)>=0) and np.all(key!=0) and np.all(key==key.astype(int)) and
          np.all(np.hypot(dx,dz)>0) and min(dx.min(),dz.min())>=0,'Invalid vehicle extents')
    check(len(np.unique(tick.astype(np.int64)*1000000+key.astype(np.int64)))==len(tick),'Duplicate vehicle sample')
    poses=np.array([r['before'] for r in ledger])
    check(np.array_equal(poses[idx],phase),'Stale pin references')
    check(np.all(abs(x)<=136+R+dx+.0001) and np.all(abs(z-shift/2)<=shift/2+4+dz+.0001),'Rectangle filter')
    margin=np.where(phase==STEPS,abs(z-shift),abs(z))-dz-R
    sign=-1 if points is not None and points[0,0,0]>points[0,-1,0] else 1
    bow=points is not None and np.ptp(points[0,:,2])>.1
    if bow:
        use=phase==0
        home=offset()
        margin[use]=arc_margin(x[use],z[use],dx[use],dz[use],abscissas(home),home)
    for i in np.nonzero((phase>0)&(phase<STEPS))[0]:
        pts=points[int(phase[i])]
        xp=(pts[:,0]-points[0,N//2,0])*sign
        zp=(pts[:,2]-points[0,N//2,2])*sign
        a=(xp[:-1]<=(x[i]+dx[i]+R))&(xp[1:]>=(x[i]-dx[i]-R))
        if not a.any():
            margin[i]=abs(z[i]-zp[0 if x[i]<0 else -1])-dz[i]-R
            continue
        included=zp[np.r_[a,False]|np.r_[False,a]]
        margin[i]=max(included.min()-z[i],z[i]-included.max())-dz[i]-R
    check(np.max(abs(gap-margin))<.0005,'Envelope distance mismatch')
    in_strip=((z+dz)>=-R)&((z-dz)<=shift+R)
    counts={}
    for label,mask in (('boxes',np.ones_like(idx,dtype=bool)),('contacts',gap<=0),
                      ('swept_live',in_strip&(key>0)),('swept_parked',in_strip&(key<0))):
        count=np.bincount(idx[mask],minlength=len(ledger))
        check(np.array_equal(count,[r[label] for r in ledger]),'Projection totals for '+label)
        counts[label]=int(count.sum())
    closest=int(gap.argmin())
    changing=np.array([r.get('after',r['before'])!=r['before'] for r in ledger])[idx]
    states=np.array([r.get('state',-1) for r in ledger])[idx]
    counts.update(min_gap_m=round(float(gap.min()),6),closest_tick=int(tick[closest]),
                  closest_vehicle=int(key[closest]),partway_contacts=int(np.count_nonzero((gap<=0)&(phase>0)&(phase<STEPS))),
                  contact_while_advancing=int(np.count_nonzero((gap<=0)&changing)),
                  vehicles_flagged=len(np.unique(key[gap<=0])))
    if episodes is not None:
        for vehicle in np.unique(key[gap<=0]):
            entries=np.flatnonzero((gap<=0)&(key==vehicle))
            cut=(np.diff(tick[entries])!=1)|(np.diff(states[entries])!=0)
            for span in np.split(entries,np.flatnonzero(cut)+1):
                worst=span[gap[span].argmin()]
                episodes.append(dict(id=int(vehicle),state=int(states[worst]),
                    begin=int(tick[span[0]]),end=int(tick[span[-1]]),samples=len(span),
                    advancing=int(changing[span].sum()),worst_tick=int(tick[worst]),
                    pose=int(phase[worst]),min_gap_m=round(float(gap[worst]),6)))
    return counts

def body_evidence(folder,out,ledger,pts,shift):
    episodes=[]
    from targets import review as behaviour
    samples=np.loadtxt(folder/'envelope.csv',skiprows=1,delimiter=',')
    body=exposure(samples,ledger,pts,episodes,shift)
    witness=behaviour(folder,out,samples,(pts[0,N//2,0],pts[0,N//2,2]),-1 if (folder/'reverse.txt').exists() else 1)
    if witness is not None:body['behaviour']=witness
    if episodes:
        labels={int(v['id']):v['name'] for v in rows(folder/'fleet.csv')}
        seen=defaultdict(list)
        keys={v['id'] for v in episodes}
        for row in rows(folder/'life.csv'):
            if int(row['id']) in keys:seen[int(row['id'])].append(row)
        for episode in episodes:
            prior=[r for r in seen[episode['id']] if int(r['tick'])<=episode['worst_tick']]
            current=prior[-1] if prior and prior[-1]['kind']=='enter' else None
            episode['model']=labels[int(current['model'])] if current else ''
            episode['identity']=int(current['identity']) if current else None
        write_csv(out/'rail_contacts.csv',list(episodes[0]),(r.values() for r in episodes))
    return body


def cancelled(folder,out,strip,end):
    shift=profile(folder)
    events=list(rows(folder/'actions.csv'))
    changes=[r for r in events if r['old']!=r['new']]
    check([r['action'] for r in changes]==['WITHDRAW','CANCEL_SAME_DIRECTION'],'Unexpected cancellation')
    begin,stop=[int(r['tick']) for r in changes]
    ledger=[{k:int(v) for k,v in r.items()} for r in rows(folder/'rail.csv')]
    check(len(ledger)==end and tuple(ledger[0])==LABELS,'Cancelled rail coverage')
    for t,r in enumerate(ledger,1):
        check(t==r['tick'] and r['state']==int(begin<t<=stop) and not r['returning'] and
              r['after']==r['before']==0 and min(r.values())>=0,'Cancelled after movement')
    terminals.review(folder,out,ledger)
    geom,points=knots(folder,strip)
    body=body_evidence(folder,out,ledger,points,shift)
    result=dict(cancelled=stop,closed_ticks=stop-begin,checked_ticks=end,geometry=geom,body=body,
                due_ticks=sum(r['due'] for r in ledger),movement_ticks=0,verified_exchange=False,
                raw_ledger=digest(folder/'rail.csv'))
    import gzip
    (out/'cancelled.csv.gz').write_bytes(gzip.compress((folder/'rail.csv').read_bytes(),mtime=0))
    to_json(out/'cancelled_rail.json',result)
    return result

def review(folder,out,strip,end,partial=False):
    marker=folder/'rail.txt'
    if not marker.exists():
        check(not any((folder/(f+'.csv')).exists() for f in ('pins','rail','envelope')),'Unmarked rail')
        return None
    shift=profile(folder)
    events=defaultdict(list)
    for e in rows(folder/'actions.csv'):events[int(e['tick'])].append(e)
    ledger=[{k:int(v) for k,v in r.items()} for r in rows(folder/'rail.csv')]
    check(len(ledger)==end and tuple(ledger[0])==LABELS,'Rail schema or duration')
    def keyed(name):
        return {int(r['tick']):r for r in rows(folder/(name+'.csv'))}
    terminals.review(folder,out,ledger)
    timing_result=timing(ledger,keyed('protection'),keyed('checks'),events,partial)
    geom,pts=knots(folder,strip)
    body=body_evidence(folder,out,ledger,pts,shift)
    unknown=sum(r['unknown']>0 for r in ledger)
    accepted=not partial and body['contacts']==0 and body['min_gap_m']>.0005 and unknown==0
    # Keep every motion and veto record around the stroke, and all close calls.
    fields=list(LABELS)
    archive=[r for r in ledger if r['due'] or r['contacts'] or r['unknown'] or r['before']!=r['after']]
    write_csv(out/'motion.csv',fields,([r[k] for k in fields] for r in archive))
    result=dict(verified=accepted,geometry=geom,movement=timing_result,body=body,unknown_ticks=unknown,
        files={name:digest(folder/name) for name in ('rail.csv','pins.csv','envelope.csv')},
        interpretation='Simulation tick projections, conservative rectangular envelope, no structural or real-road validation.')
    to_json(out/('partial_rail.json' if partial else 'rail.json'),result)
    return result
