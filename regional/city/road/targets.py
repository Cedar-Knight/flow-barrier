"""Independent diagnostic readout of native motion targets near the rail.

Do not treat an AI target as a completed manoeuvre or a parking success.
"""
import math
import numpy as np
from audit import check,rows,write_csv,digest

def check_samples(cards,envelope,origin,sign=1):
    t,k,step,x,z,_,_,gap=envelope.T
    mask=(k>0)&((gap<=0)|((gap<.5)&(t%8==0)))
    expected=envelope[mask]
    check(len(cards)==len(expected),'Missing proximity record')
    hits=[]
    seen=set()
    for card,(tick,key,phase,px,pz,dx,dz,dist) in zip(cards,expected):
        check((int(card['tick']),int(card['id']),int(card['step']))==(tick,key,phase),
              'Proximity timing')
        check(all(card[k] in ('0','1') for k in ('parking','arriving','waiting')),
              'Invalid behaviour bit')
        check(abs(float(card['gap'])-dist)<.00001,'Incorrect proximity')
        x,z=map(float,(card['x'],card['z']))
        check(abs(x-origin[0]-sign*px)<.0005 and abs(z-origin[1]-sign*pz)<.0005,'Incorrect body position')
        check(all(math.isfinite(float(card[k])) for k in ('to_x','to_z','last_x','last_z')),
              'Unknown motion target')
        if dist<=0:hits.append(card)
        seen.add((int(card['id']),int(card['identity'])))
    info=dict(samples=len(expected),vehicle_keys=len(seen),active_contacts=len(hits),
        parking_ticks=sum(int(c['parking']) for c in hits),
        arriving_ticks=sum(int(c['arriving']) for c in hits),
        waiting_ticks=sum(int(c['waiting']) for c in hits))
    return info,hits

def review(folder,out,envelope,origin,sign=1):
    source=folder/'near-divider.csv'
    if not source.exists():return None
    data=list(rows(source))
    result,hits=check_samples(data,envelope,origin,sign)
    if hits:write_csv(out/'near_contacts.csv',list(hits[0]),(r.values() for r in hits))
    result['raw']=digest(source)
    return result
