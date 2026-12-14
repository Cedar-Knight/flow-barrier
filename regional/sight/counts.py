"""Offline reconstruction of the non-visual five-station control comparator.

Each test-road trip must cross each observed line exactly once. Reconstruct
occupancy and directional flow from the recorded native positions, then let
the independent decision replayer consume aggregate packets only.
"""
from __future__ import annotations
import numpy as np


def packets(a,slot,size,fields,step,check):
    check(size in (1,2,5) and slot in range(5) and step==128,'bad counter configuration')
    r=a['reference']
    order=np.lexsort(([v['t'] for v in r],[v['trip'] for v in r]))
    trips,times,direction=np.asarray([[v[k] for v in r] for k in ('trip','t','d')],dtype=np.int64)[:,order]
    x=np.asarray([v['x'] for v in r],dtype=np.float32)[order]
    prev=np.roll(x,1)
    inside=np.r_[False,(np.diff(trips)==0)]
    check((np.diff(times)[inside[1:]]==1).all() and (times>=1).all(),'time gap in native truth')
    count=int(a['result'][0]['trips'])
    check(np.array_equal(np.unique(trips),np.arange(count)),'traffic reference missing a trip')
    buckets=(times+step-1)//step
    last=int(buckets.max())
    lag=16
    speed16=np.abs(x-np.roll(x,lag))/np.float32(lag)
    slow=speed16<np.float32(.10)
    cameras=[]
    for site in range(size):
        origin=np.float32(-61+slot*18 if size==1 else (-61,11,-43,-25,-7)[site])
        pa=prev-origin;pb=x-origin
        region=inside&(pb>=14)&(pb<40)
        check((trips[region]==np.roll(trips,lag)[region]).all() and
              ((times-np.roll(times,lag))[region]==lag).all(),'short speed baseline')
        messages=np.zeros((last+1,18),np.float32)
        messages[:,0:3]=[step,step,1.]
        for d in range(2):
            k=3+7*d
            mask=inside&(direction==d)
            if d==0:
                ent=mask&(pa<20)&(pb>=20)
                ext=mask&(pa<30)&(pb>=30)
            else:
                ent=mask&(pa>30)&(pb<=30)
                ext=mask&(pa>20)&(pb<=20)
            for events in ent,ext:
                hits=np.bincount(trips[events],minlength=count)
                expected=np.bincount(trips[~inside&(direction==d)],minlength=count)
                check(np.array_equal(hits,expected),'missed or extra physical crossing')
            # Unity can update a vehicle by more than 10 m in one tick.
            # Both edges can then occur in the same sample. Test their
            # chronological order along the actual signed increment.
            def crossed_at(hit,line):
                return times[hit]-1+(line-pa[hit]).astype(float)/(pb[hit]-pa[hit])
            start=crossed_at(ent,20 if d==0 else 30)
            end=crossed_at(ext,30 if d==0 else 20)
            check(np.array_equal(trips[ent],trips[ext]) and (start<end).all(),'line ordering')
            def total(mask,weights=None):
                return np.bincount(buckets[mask],weights=None if weights is None else weights[mask],minlength=last+1)
            messages[:,k]=total(ext)
            messages[:,k+1]=total(ent)
            messages[:,k+2]=total(ext)
            active=region&mask
            n=total(active)
            messages[:,k+3]=n/step
            messages[:,k+4]=total(active&slow)/np.maximum(n,1)
            speed=total(active,np.minimum(1.,speed16.astype(np.float64)/.55))
            messages[:,k+5]=np.where(n>0,speed/np.maximum(n,1),1.)
            messages[:,k+6]=n>0
        # Include every decision, even a final empty window after all users left.
        site_packets={}
        for v in a['votes']:
            t=int(v['t'])
            if t==0:continue
            check(t%step==0,'counter step')
            idx=t//step
            if idx>last:
                values=np.zeros(18,np.float32)
                values[:3]=[step,step,1.]
                values[8]=values[15]=1.
            else:values=messages[idx]
            site_packets[str(t)]=dict(zip(fields,map(str,values),strict=True))
        cameras.append(site_packets)
    return cameras
