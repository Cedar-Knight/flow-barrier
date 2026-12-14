"""Same-scene demand audit, after the game exits. Never imported by the mod.

The reference sees all test vehicles at each shutter instant. It inherits the
delivered times and sensor spacing. The comparison keeps the recorded lane
width and movement. It tests the vote, not a new traffic trajectory.
"""
from __future__ import annotations
import argparse
from collections import Counter
from pathlib import Path
import json
import math
from statistics import mean
import numpy as np
from verify import WORK,END,WINDOW,rows,check,exposures,sha
from ledger import Native,decisions
from tracking import Settings
from records import write_csv,to_json


class Silent(Native):
    """This score needs timing and poses only. RGB re-inference is a separate check."""
    def __init__(self,packets):
        self.times=np.array(list(map(float,packets)))
        check(len(self.times)>2 and min(np.diff(self.times))>0,'clock not increasing')


def truth(times,qty,gt,at,maximum):
    # Only count a crossing when a frame at or beyond it has been delivered.
    # Use original inter-exposure gaps even for a partially included segment.
    k=int(np.searchsorted(times,at))
    check(k<len(times) and times[k]==at,'unknown shutter')
    j=max(0,int(np.searchsorted(times,at-WINDOW,'right'))-1)
    stamps=times[j:k+1]
    gap=np.diff(stamps)
    dt=np.diff(np.maximum(stamps,at-WINDOW))
    dt[gap>maximum]=0
    valid=float(dt.sum())
    span=float(min(WINDOW,at-stamps[0]))
    summary=np.zeros((2,7),float)
    for pair in gt:
        d=0 if pair.sign>0 else 1
        if pair.start<=at:
            first=times[np.searchsorted(times,pair.start)]
            if first>at-WINDOW:summary[d,1]+=1
        if pair.stop<=at:
            last=times[np.searchsorted(times,pair.stop)]
            if last>at-WINDOW:
                summary[d,0]+=1
                summary[d,2]+=1
    for d,r in enumerate(summary):
        n,q,v=dt@qty[j:k,d,:]
        r[3]=n/max(1.,valid)
        r[4]=q/n if n else 0.
        # Neither appearance score nor absolute speed enters the controller.
        r[5]=min(1.,v/(n*.55)) if n else 1.
        r[6]=float(n>0)
    return (span,valid,max(gap,default=0.),*summary.ravel())


def compare(home,info,packets,slot):
    number=int(info['round'])
    cfg=Settings(outer=8.75)
    size=int(info['policy'][-1])
    fields=('w_at','e_at','m1_at','m2_at','m3_at')[:size]
    inputs=[];metrics=[];stat=[]
    messages=list(rows(home/'votes.csv'))
    for site,field in enumerate(fields):
        original=packets[number,site]
        stream=Silent(original)
        place=-61+18*slot if size==1 else (-61,11,-43,-25,-7)[site]
        gt,qty=stream.crossing(home,site,place,cfg)
        stat.append(dict(site=site,position=place+25,samples=stream.length,reference=len(gt)))
        readings={}
        for order,v in enumerate(messages):
            t=int(v['t'])
            check(t==WINDOW*order,'missing or duplicated vote')
            if not v[field]:continue
            at=float(v[field])
            live=original[v[field]]
            raw=truth(stream.times,qty,gt,at,cfg.max_gap)
            readings[at]=raw
            valid_image=float(live['model_ms'])>=0
            same_span=math.isclose(raw[0],float(live['span']),abs_tol=.0001)
            same_gap=math.isclose(raw[2],float(live['gap']),abs_tol=.0001)
            check(same_span and same_gap,'clock or coverage mismatch')
            # A black frame is a sensor failure, not missing truth.
            check(float(live['valid'])<=raw[1]+.0001,'impossible usable span')
            if t>=END or at<WINDOW:continue
            for d,way in enumerate(('f','b')):
                fields0=('pairs','in','out','stock','stopped')
                values=[float(live[k+'_'+way]) for k in fields0]
                actual=raw[3+7*d:8+7*d]
                metrics.append([number,site,place+25,t,at,d,int(valid_image and
                    float(live['valid'])>=104 and float(live['gap'])<=21 and t-at<=28),
                    *[z for u in range(4) for z in (actual[u],values[u])],
                    actual[3]*actual[4],values[3]*values[4]])
        inputs.append(readings)
    result=decisions(home,inputs)
    commands=[]
    for control,row in zip(rows(home/'decisions.csv'),result,strict=True):
        t,width,src,live,wanted,usable=row[:6]
        # Exclude the warm-up at zero, movement, and mandatory shutdown.
        # Keep all remaining times, including camera outages and neutral votes.
        include=bool(t>0 and t<END and src=='sensor')
        commands.append([number,t,width,src,int(include),int(usable),int(control['usable']),
                         int(wanted),int(live)])
    return stat,metrics,commands


def totals(metrics,commands):
    d=np.array(metrics,float)
    include=[r for r in commands if r[4]]
    changed=[r for r in include if r[7]!=r[2]]
    offered=[r for r in include if r[8]!=r[2]]
    yes=lambda rows:sum(r[7]==r[8] for r in rows)
    error=lambda k:float(np.abs(d[:,k+1]-d[:,k]).sum())
    volume=float(d[:,7].sum())
    return dict(windows=len(d),usable=int(d[:,6].sum()),volume=volume,predicted=float(d[:,8].sum()),
        volume_abs=error(7),stock_abs=error(13),queue_abs=error(15),wape=error(7)/volume if volume else None,
        stock_mae=error(13)/len(d),queue_mae=error(15)/len(d),trials=len(include),agreed=yes(include),
        changes=len(changed),matched=yes(changed),requests=len(offered),correct=yes(offered),
        both_usable=sum(r[5] and r[6] for r in include))


def score(session,out,only=None):
    check('Exit dedicated session' in (session/'session.log').read_text(encoding='utf-8-sig'),'running')
    slot=int((session/'rig.txt').read_text(encoding='ascii').splitlines()[0])
    packets=exposures(session)
    results={};metrics=[];commands=[]
    for home in sorted(session.glob('run-*-*')):
        if not (home/'result.csv').exists():continue
        info=next(rows(home/'setup.csv'))
        num=int(info['round'])
        if only and num not in only:continue
        stations,values,advice=compare(home,info,packets,slot)
        metrics.extend(values);commands.extend(advice)
        agg=totals(values,advice)
        print(session.name,num,info['policy'],info['profile'],
              'volume %.2f%% stock %.3f'%(100*agg['wape'],agg['stock_mae']),
              'agreement %d/%d change %d/%d'%(agg['agreed'],agg['trials'],agg['matched'],agg['changes']),flush=True)
        results[str(num)]=dict(stations=stations,**agg)
    check(results,'empty session')
    out.mkdir(parents=True,exist_ok=False)
    write_csv(out/'windows.csv','round site position time shutter direction usable volume count entries in exits out stock estimated_stock queue estimated_queue',metrics)
    write_csv(out/'commands.csv','round t width source include truth_usable live_usable truth live',commands)
    files=[session/'optical.csv',*session.glob('evaluation-*.csv')]
    check(len(files)>=2,'pose samples missing')
    result=dict(session=session.name,rounds=results,all=totals(metrics,commands),source={p.name:sha(p) for p in files},
                files={p.name:sha(p) for p in out.glob('*.csv')})
    to_json(out/'summary.json',result)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('sessions',nargs='+')
    p.add_argument('--out',default='shutter')
    p.add_argument('--only',type=int,nargs='+')
    args=p.parse_args()
    for tag in args.sessions:
        score(WORK/tag,WORK/tag/args.out,args.only)
