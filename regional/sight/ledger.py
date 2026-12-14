"""Independent field-of-view evaluation on the controlled CS1 road.

Truth comes from the native car samples on the moving-lane arm, including
cars missed by the camera. GetSmoothPosition is sampled immediately
after the RGB capture. No fixed clock offset, trajectory alignment or
assumed conversion of simulation frames to seconds.
"""
from __future__ import annotations
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

import numpy as np
from verify import WORK,rows,check,replay,sha,END
VISION=Path(__file__).resolve().parents[1]/'vision'
sys.path.insert(0,str(VISION))
from frames import Feed
from tracking import Settings
from worker import Station
from score import match,infer,cache
from window import windows
from records import write_csv,to_json


class Native:
    def __init__(self,path,key):
        self.key=key
        self.feed=Feed(path/'camera'/key)
        self.times=np.array([t.time for t in self.feed.ticks])

    def crossing(self,home,site,offset,params):
        """Recover the true road poses at exactly the same exposure clock.

        Each spawned, non-articulated car crosses the strip once. This test
        fails if a missed render, an ambiguous vehicle reuse or an incomplete
        sequence prevents recovery of even one passage. Never choose the
        nearest detector hit to infer the reference.
        """
        from reference import Point,Reference
        session=home.parent
        num=int(next(rows(home/'setup.csv'))['round'])
        table=session/f'evaluation-{site}.csv'
        check(table.is_file(),'Smooth pose log required. Physics-only pilot is not scoreable.')
        ids=defaultdict(list)
        for r in rows(home/'trips.csv'):
            if r['policy']=='tidal':ids[int(r['vehicle'])].append(r)
        self.paths=defaultdict(list);self.length=len(self.times)
        count=0
        for v in rows(table):
            if int(v['round'])!=num:continue
            i=int(v['frame']);tm=float(v['time']);vid=int(v['vehicle'])
            check(i<len(self.times) and tm==self.times[i],'wrong exposure time')
            if not vid:
                check(i==count,'missing exposure sentinel')
                count+=1
                continue
            check(i==count-1,'pose without header')
            # Use both bracketing poses even when the earlier one was behind
            # the lens. A low frame rate must not remove actual crossings
            # from the denominator. Ignore the spawn and retirement portals.
            x,z=-float(v['z']),float(v['x'])-offset
            if abs(float(v['x']))>75:continue
            check(abs(x)<=8.75 and abs(float(v['y']))<3,'off-road position in evaluation')
            potential=[p for p in ids[vid] if int(p['spawn'])-32<=tm<=int(p['retire'])+12]
            if len(potential)>1:
                # Rendered vehicles are only counted once in the central band.
                potential=[p for p in potential if int(p['spawn'])<=tm<=int(p['retire'])]
            check(len(potential)==1,f'ambiguous exposure for {vid} at {tm}')
            trip=potential[0]
            n=int(trip['id'])
            angle=float(v['heading'])
            check(angle*(1-2*int(trip['direction']))>.75,'heading or lease mismatch')
            route=self.paths[n]
            check(not route or route[-1].frame<i,'duplicate car')
            route.append(Point(i,tm,x,z,angle,1,False,False,False,1,0))
        check(count==self.length,'sensor/reference length mismatch')
        events,stock,_,_=Reference.counts(self,params)
        expected=int(next(rows(home/'result.csv'))['trips'])
        check(len(events)==expected and {q.key for q in events}==set(range(expected)),
              f'incomplete render trajectory set {len(events)} of {expected}')
        return events,stock


def clip(stream,home,site,location,params,items):
    gt,qty=stream.crossing(home,site,location,params)
    packets=stream.feed.ticks
    estimated,pred,released,lines,elapsed,traces=infer(packets,items,params,True)
    links=match(gt,pred)
    station=Station(params)
    totals={}
    for pkt,det in zip(packets,items,strict=True):
        totals[pkt.time]=station.read(pkt,det,True)
    timestamps=stream.times
    t1=[timestamps[min(len(timestamps)-1,int(np.searchsorted(timestamps,p.stop)))] for p in gt]
    actual=windows(timestamps,qty,gt,period=128,observed=t1)
    measured=windows(timestamps,estimated,pred,period=128,observed=released)
    error=lambda k:sum(abs(a[k]-b[k]) for a,b in zip(actual,measured,strict=True))
    denom=sum(r['volume'] for r in actual)
    correct=len(links)
    result=dict(n=len(stream.times),reference=len(gt),observed=len(pred),matches=correct,
                false=len(pred)-correct,missed=len(gt)-correct,
                f1=2*correct/(len(gt)+len(pred)),precision=correct/max(1,len(pred)),recall=correct/len(gt),
                windows=len(actual),reference_volume=denom,volume_abs=error('volume'),stock_abs=error('stock'),
                queue_abs=error('queue'),stock_mae=error('stock')/len(actual),queue_mae=error('queue')/len(actual),
                volume_wape=error('volume')/denom)
    for d,sign in enumerate((1,-1)):
        real=sum(a.sign==sign for a in gt)
        count=sum(a.sign==sign for a in pred)
        hit=sum(gt[i].sign==sign for i in links)
        result['in' if d==0 else 'out']=dict(reference=real,count=count,matched=hit)
    if links:
        result['lateral_mae']=mean(abs(gt[i].x-pred[j].x) for i,j in links.items())
        result['time_mae']=mean(abs(gt[i].stop-pred[j].stop) for i,j in links.items())
        result['clock_offset']=mean(gt[i].stop-pred[j].stop for i,j in links.items())
    result['queue_sum']=sum(q['queue'] for q in measured)
    result['true_queue_sum']=sum(q['queue'] for q in actual)
    events=[[stream.key,i,*p[:6],links.get(i,'')] for i,p in enumerate(gt)]
    reverse={j:i for i,j in links.items()}
    counts=[[stream.key,i,*p,released[i],reverse.get(i,'')] for i,p in enumerate(pred)]
    times=[[stream.key,r['interval'],r['end'],r['sign'],*[v[k] for k in ('volume','stock','queue') for v in (r,s)]]
             for r,s in zip(actual,measured)]
    return result,totals,events,counts,times


def decisions(path,values):
    """Re-read a different field gate on the RECORDED tape. No effect is predicted."""
    controls=list(rows(path/'decisions.csv'))
    offers=list(rows(path/'votes.csv'))
    lines=[];trace=[]
    for d,v in zip(controls,offers,strict=True):
        t=int(d['frame'])
        width=int(d['width'])
        moving=int(d['moving'])
        # Hold the recorded actuator state fixed. Extract the moving direction
        # from the physical record instead of the original controller output.
        c=next((x for x in rows(path/'changes.csv') if int(x['closed'])<t<=int(x['opened'])),None)
        pending=int(c['new'])-int(c['old']) if c else 0
        check(bool(c)==bool(moving),'pending')
        packet=[t,width,pending,int(t>=END)]
        for j,field in enumerate(('w_at','e_at','m1_at','m2_at','m3_at') if len(values)==5 else ('w_at','e_at')):
            if not v[field]:
                packet.append('-')
            else:
                at=float(v[field]);packet.extend([at,*values[j][at],0.])
        lines.append(','.join(map(str,packet)))
    decoded=replay(len(values),lines,WORK/'Trace.exe')
    for d,msg in zip(controls,decoded,strict=True):
        t=int(d['frame'])
        src=d['source']
        trace.append([int(t),int(d['width']),src,int(d['policy']),int(msg[2]),int(msg[1]),*msg[4:9]])
    return trace


def evaluate(session,model,cfg,out,only=None,require=False):
    base=WORK/'readbacks'/session.name
    cache_dir=base/model
    record=json.loads((cache_dir/'run.json').read_text())
    if require:
        check(sha(session/'inference/lens.onnx')==record['model'],'different live weights')
        _,high,low=(session/'lens.txt').read_text().splitlines()
        check((cfg.high,cfg.low)==(float(high),float(low)),'different live thresholds')
    out.mkdir(parents=True,exist_ok=False)
    slot=int((session/'rig.txt').read_text().splitlines()[0])
    stats={};advice=[];gt=[];counts=[];windows=[]
    for h in sorted(session.glob('run-*-*')):
        if not (h/'result.csv').is_file():continue
        info=next(rows(h/'setup.csv'))
        num=int(info['round'])
        if only and num not in only:continue
        n=int(info['policy'][-1]);values=[]
        for j in range(n):
            key='r%02ds%d'%(num,j)
            source=next(v for v in record['captures'] if v['key']==key)
            st=Native(base,key)
            check(source['sha_rgb']==sha(session/f'camera-{num}-{j}.raw') and
                  source['output']==sha(cache_dir/(key+'.npz')) and
                  source['sha_mount']==sha(base/'camera'/key/'mount.csv'),'changed recording')
            location=-61+slot*18 if n==1 else (-61,11,-43,-25,-7)[j]
            metrics,totals,e,v,z=clip(st,h,j,location,cfg,cache(cache_dir,st)[0])
            gt.extend(e);counts.extend(v);windows.extend(z);values.append(totals)
            stats[key]=dict(**metrics,profile=info['profile'],sites=n)
            print(key,'F1 %.3f WAPE %.3f stock %.3f queue %.3f'%(metrics['f1'],metrics['volume_wape'],
                    metrics['stock_mae'],metrics['queue_mae']),metrics['matches'],metrics['observed'],metrics['reference'],flush=True)
        result=decisions(h,values)
        if require:
            check(all(r[3]==r[4] for r in result),'changed decision')
        actions=[v[:5] for v in result if v[2]=='sensor' and (v[1]!=v[4] or v[1]!=v[3])]
        print('Recorded vs replay',actions[:6],flush=True)
        advice.extend([[num,*v] for v in result])
    check(stats,'No complete round')
    write_csv(out/'advice.csv','round t width source recorded recomputed usable valid vote streak forward backward',advice)
    write_csv(out/'reference.csv','site idx trip sign start stop x speed matched',gt)
    write_csv(out/'counts.csv','site idx token sign start stop x speed quality received matched',counts)
    write_csv(out/'intervals.csv','site k end sign volume counted stock predicted_stock queue predicted_queue',windows)
    to_json(out/'metrics.json',dict(name=session.name,model=model,outer=cfg.outer,high=cfg.high,low=cfg.low,
            clips=stats,prediction=sha(cache_dir/'run.json'),files={p.name:sha(p) for p in out.glob('*.csv')}))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('session')
    p.add_argument('model')
    p.add_argument('tag')
    p.add_argument('--high',type=float,default=.65)
    p.add_argument('--low',type=float,default=.15)
    p.add_argument('--outer',type=float,default=8.75)
    p.add_argument('--only',type=int,nargs='+')
    p.add_argument('--live',action='store_true')
    a=p.parse_args()
    evaluate(WORK/a.session,a.model,Settings(a.high,a.low,outer=a.outer),
             WORK/'readbacks'/a.session/a.tag,a.only,a.live)
