"""Aggregate causal local measurements, without access to an evaluation source."""
import numpy as np

PERIOD=256


def pressure(volume,occupants,slow):
    """Local directional advisory, not an authorization to move a barrier.

    One unit is a passage per interval. Stopped stock receives additional
    weight to distinguish a saturated direction from an empty detector.
    """
    return volume+.75*occupants+1.75*slow


def vote(forward,reverse):
    gap=forward-reverse
    if abs(gap)<2.0 or max(forward,reverse)<3.0:return 0
    if abs(gap)/max(.001,forward+reverse)<.22:return 0
    return 1 if gap>0 else -1


def windows(times,counts,events,period=PERIOD,observed=None):
    """Exposure-weighted stock and slow stock. Each row covers one direction.

    Live outputs use the clock at observation, never back-date a new crossing
    to make it available in an earlier control interval.
    """
    if observed is None:observed=[x.stop for x in events]
    if len(events)!=len(observed):raise ValueError('Consumption clock')
    end=int(times[-1]//period)
    if end==0:return []
    out=np.zeros((end,2,5))
    for i in range(1,len(times)):
        t0=times[i-1];t1=times[i]
        # Causal left sample-and-hold, no use of a later observed state.
        k=int(t0//period)
        if k>=end:break
        while k<end and k*period<t1:
            a=max(t0,k*period);b=min(t1,(k+1)*period)
            out[k,:,1:4]+=(b-a)*counts[i-1,:,:3]/period
            if t1-t0<=16:out[k,:,4]+=(b-a)/period
            k+=1
    for p,t in zip(events,observed):
        slot=max(0,int(np.ceil(t/period))-1)
        if slot<end:out[slot,0 if p.sign>0 else 1,0]+=1
    result=[]
    for j,f in enumerate(out):
        p=pressure(f[:,0],f[:,1],f[:,2])
        choice=vote(*p) if f[0,4]>=.88 else 0
        for i,r in enumerate(f):
            result.append(dict(interval=j,end=(j+1)*period,sign=1 if i==0 else -1,
                               volume=int(r[0]),stock=float(r[1]),queue=float(r[2]),
                               speed=float(r[3]/r[1]) if r[1]>1e-6 else None,coverage=float(r[4]),
                               pressure=float(p[i]),vote=choice))
    return result
