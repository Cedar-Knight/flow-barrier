"""Read native tidal-road poses for the player-only traffic diagram.

The renderer never feeds control. Every unique state in the visible road
window is stored at its first simulation tick and held to the next update.
Horizontal coordinates are millimetres. The two motor units follow the
same 68 rigid links as the in-game model. Logged checksums are audited
before any data are copied to the browser.
"""
from __future__ import annotations
import argparse
import csv
from functools import lru_cache
import json
from math import sqrt,hypot,atan2,degrees
from pathlib import Path
from replicate import DATA,HERE,CHANGES,read,rows,ints,ensure,fingerprint

PHYSICAL=HERE.parent/'show/src/Articulation.cs'
OUT=HERE/'evidence/road.json'
SAMPLES=416
LINKS=68


def smooth(t):
    u=min(1,max(0,t))
    return u*u*u*(10+u*(6*u-15))


@lru_cache(None)
def joints(frame):
    # Integrate from the centre for one half, then reflect. The rigid segments
    # shorten the longitudinal span as soon as they are no longer straight.
    t=frame/SAMPLES
    side=LINKS//2
    half=[]
    for j in range(side+1):
        distance=1-j/side
        wait=.585*distance*(1+distance-distance*distance)
        z=.4*smooth(t)+4.6*smooth((t-wait)/.415)
        if j:
            x0,z0=half[-1]
            x=x0+sqrt(4-(z0-z)**2)
        else:x=0.
        half.append((x,z))
    return [(-x,z) for x,z in reversed(half[1:])]+half


@lru_cache(None)
def model():
    table=[];roll=0
    for i in range(SAMPLES+1):
        chain=joints(i)
        old=joints(max(0,i-1))
        x,z=chain[-1]
        m=chain[17][1];c=chain[34][1]
        roll+=hypot(x-old[-1][0],z-old[-1][1])/.323
        ang=[degrees(atan2(b[1]-a[1],b[0]-a[0])) for a,b in zip(chain,chain[1:])]
        bend=max(abs(b-a) for a,b in zip(ang,ang[1:]))
        travel=max(hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(old,chain,strict=True))
        ensure(len(chain)==LINKS+1 and bend<10 and travel<.09,'chain limit')
        for a,b in zip(chain,chain[1:]):ensure(abs(hypot(b[0]-a[0],b[1]-a[1])-2)<1e-9,'link stretch')
        table.append([x,z,m,c,roll,bend,travel])
    return table


def alignment(move,trace):
    a,b,start,clear,flip,open_t=move
    direction=b-a;base=5*(a-2)
    ensure(flip-clear==SAMPLES and open_t-flip==128 and abs(direction)==1,'movement length')
    for i,(pose,sample) in enumerate(zip(model(),trace,strict=True)):
        x,z,quarter,centre,roll,bend,travel=pose
        ensure(ints(sample,'t closed old new step')==(clear+i,start,a,b,i),'sample order')
        for label,v in zip(('end_x','end_z','quarter_z','center_z','wheel_rad','max_bend','max_step'),
                 (x,base+z*direction,base+quarter*direction,base+centre*direction,roll*direction,bend,travel),strict=True):
            ensure(abs(float(sample[label])-v)<1e-8,'motion drift '+label)


def gates(folder,moves):
    rows0=rows(folder/'interlock.csv')
    samples=rows(folder/'motion.csv')
    ensure(len(samples)==len(moves)*(SAMPLES+1),'motion length')
    events=[];offset=0
    for idx,move in enumerate(moves):
        old,new,a,b,c,d=move
        alignment(move,samples[idx*417:idx*417+417])
        last=None
        for t in range(a,d+1):
            r=rows0[offset];offset+=1
            key=ints(r,'physical registered confirmed')
            ensure(ints(r,'t closed')==(t,a) and min(key)>=0,'unconfirmed physical clock')
            if t>=b-1:ensure(key==(0,0,int(t>=b)),'movement readback')
            if key!=last or t==a:
                events.append([t,*key])
                last=key
    ensure(len(rows0)==offset,'unexpected closure')
    return events,offset


def trace(folder):
    actual=sorted([x for x in rows(folder/'trips.csv') if x['policy']=='tidal'],key=lambda x:int(x['id']))
    moves=[ints(row,' '.join(CHANGES)) for row in rows(folder/'changes.csv')]
    cutoff,scans=gates(folder,moves)
    gate=rows(folder/'changes.csv')
    tracks=[]
    n=len(actual)
    for j,r in enumerate(actual):
        key,spawn,finish,retire,d,channel,middle=ints(r,'id spawn finish retire direction channel center')
        lane=channel if channel<=2 else 6-channel
        ensure(j==key and d==int(channel>2),'reused identity')
        tracks.append(dict(start=spawn,end=retire,d=d,lane=lane,cross=middle,hits=[],prior=None,last=None))
    distinct=count=0
    with (folder/'reference.csv').open(encoding='utf-8-sig',newline='') as f:
        content=csv.reader(f)
        ensure(next(content)==['t','trip','d','x','z'],'unexpected trajectory format')
        for t,idx,d,x,z in content:
            j=int(idx);clock=int(t);d=int(d)
            vehicle=tracks[j];a=vehicle['last']
            x,z=float(x),float(z)
            sign=1-2*d
            ensure(vehicle['d']==d and vehicle['start']<=clock<vehicle['end'],'temporal identity')
            ensure(abs(x)<=79.001 and abs(z-5*(vehicle['lane']-1.5))<=1.101,'position bounds')
            if a is None:ensure(x*sign < -50,'admission')
            else:ensure(clock==a+1 and -.101<=(x-vehicle['prior'][0])*sign<=24.001,'update gap')
            ensure((clock<vehicle['cross'])==(x*sign<0),'middle line')
            for old,new,start,clear,changed,opened in moves:
                if vehicle['lane']==min(old,new):ensure(clock<clear or clock>=opened,'crossing while closed')
            vehicle['last']=clock
            point=x,z
            if point!=vehicle['prior']:
                vehicle['hits'].extend((clock,round(x*1000),round(z*1000)))
                distinct+=1
            vehicle['prior']=point;count+=1
    packed=[]
    for v in tracks:
        sign=1-2*v['d']
        ensure(v['prior'] is not None and v['prior'][0]*sign>50 and len(v['hits'])>=9,'incomplete trajectory')
        packed.append([v['last'],v['cross'],*v['hits']])
    ensure(sum(a[0]-a[2]+1 for a in packed)==count,'record length')
    pose=dict(tracks=packed,gate=cutoff,segments=[list(ints(q,'seg1 seg2 seg3')) for q in gate])
    stats=dict(cars=n,poses=count,states=distinct,scans=scans,shifts=len(moves),steps=len(moves)*(SAMPLES+1))
    return pose,stats


def compile_data(trials,include=True):
    sessions={}
    overview={}
    for trial in trials:
        base=DATA/trial['session']
        j=trial['index'];profile=trial['profile']
        folder=base/f'run-{j:02d}-{profile}'
        k=folder.relative_to(DATA).as_posix()
        ensure(k not in overview,'duplicate trial')
        if base.name not in sessions:sessions[base.name]=read(base/'verified.json')[base.name]['rounds']
        proof=sessions[base.name][j-1]
        ensure(proof['number']==j and proof['profile']==profile,'different round')
        for f in ('reference','motion','changes','interlock','trips'):
            ensure(proof['files'][f]==fingerprint(folder/(f+'.csv')),'modified trajectory '+f)
        replay,stats=trace(folder)
        ensure(stats['cars']==proof['trips_per_arm'] and stats['shifts']==proof['swaps'],'run ledger')
        if include:trial['road']=replay
        overview[k]=stats
    totals={key:sum(a[key] for a in overview.values()) for key in next(iter(overview.values()))}
    debug=dict(source=fingerprint(Path(__file__)),articulation=fingerprint(PHYSICAL),plan=fingerprint(HERE/'matrix.json'),
               trials=overview,totals=totals)
    return debug


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--session',nargs='+')
    p.add_argument('--write',action='store_true')
    a=p.parse_args()
    plan=read(HERE/'matrix.json')
    ensure(plan['code']['regional/show/src/Articulation.cs']==fingerprint(PHYSICAL),'hinge formula')
    selected=[dict(session=q['name'],index=i,profile=s['profile']) for q in plan['jobs']
             if not a.session or q['name'] in a.session for i,s in enumerate(q['cases'],1)]
    debug=compile_data(selected,False)
    print('Native positions and hinge movement',debug['totals'])
    if a.session:
        ensure(not a.write,'partial replay');return
    ensure(len(debug['trials'])==75 and debug['totals']['cars']==13700,'complete report')
    if a.write and not OUT.exists():
        with OUT.open('x',encoding='utf8',newline='\n') as f:
            json.dump(debug,f,sort_keys=True,indent=2);f.write('\n')
    ensure(read(OUT)==debug,'trajectory replay archive')


if __name__=='__main__':main()
