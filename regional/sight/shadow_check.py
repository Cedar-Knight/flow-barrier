"""Independent city vote replay. Standard library and optional compiled rule.

The reference uses the local road band including invisible lead vehicles. No
vehicle identity, position or label is supplied to the image-based branch.
The counter below only processes consecutive exposures received so far.
"""
from __future__ import annotations
import argparse
from bisect import bisect_right
from collections import Counter,defaultdict
import csv
import gzip
import io
import json
from math import isclose,isfinite
from pathlib import Path
import subprocess
from ballots import FIELDS,Rule,decide,single
from replicate import HERE,ROOT,read,rows,ensure,fingerprint

BASE=ROOT/'build/regional/vision'
DATA=HERE/'shadow'
PRED=BASE/'predictions/units02-holdout'
LIMIT=8.75
CADENCE=128
PAPER=DATA/'check.json'
TABLE=DATA/'polls.csv'


def reference(key,times):
    # Crossings are stamped on receipt, never at a later inferred trip end.
    path=BASE/'corpus/score'/key/'bodies.csv.gz'
    proof=read(path.parent/'summary.json')
    ensure(fingerprint(path)==proof['files'][path.name],'reference file')
    scenes=[{} for _ in times]
    with gzip.open(path,'rt',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['role']!='0':continue
            x,y,z,h=(float(r[k]) for k in ('x','y','z','fz'))
            if abs(x)>LIMIT or abs(y)>=3 or abs(h)<=.75:continue
            d=int(h<0)
            table=scenes[int(r['frame'])]
            car=int(r['track'])
            ensure(car not in table,'reference identity')
            table[car]=(z,d)
    last={};open_paths=set();result=[]
    for i,now in enumerate(scenes):
        state=[[0,0,0,0,0,0.] for _ in range(2)]
        progress=set()
        for car,(z,d) in now.items():
            r=state[d]
            live=car in last and last[car][1]==d
            if live:
                previous=last[car][0]
                low,high=(20,30) if not d else (-30,-20)
                a,b=(previous,z) if not d else (-previous,-z)
                if car in open_paths:progress.add(car)
                if a<low<=b:
                    r[1]+=1
                    progress.add(car)
                if a<high<=b:
                    r[2]+=1
                    if car in progress:
                        r[0]+=1
                        progress.remove(car)
            if 14<=z<40:
                r[3]+=1
                if live:
                    speed=abs(z-previous)/(times[i]-times[i-1])
                    r[4]+=int(speed<.1)
                    r[5]+=min(1.,speed/.55)
        result.append(state)
        last=now;open_paths=progress
    return result


def window(times,frames,k):
    start=times[k]-CADENCE
    j=max(0,bisect_right(times,start)-1)
    gap=valid=0.
    results=[[0.]*6 for _ in range(2)]
    for i in range(j,k+1):
        if times[i]>start:
            for side in (0,1):
                for a in (0,1,2):results[side][a]+=frames[i][side][a]
        if i==k:continue
        width=times[i+1]-times[i]
        gap=max(width,gap)
        if width>16:continue
        dt=times[i+1]-max(start,times[i])
        valid+=dt
        for side in (0,1):
            for a in (3,4,5):results[side][a]+=dt*frames[i][side][a]
    out=[min(CADENCE,times[k]-times[0]),valid,gap]
    for a,b,c,n,low,speed in results:
        out.extend((a,b,c,n/max(1.,valid),low/n if n else 0,speed/n if n else 1,int(n>0)))
    return tuple(single(v) for v in out)+(0.,)


def votes(messages,compiled):
    simulator=Rule()
    answers=[]
    replay=[]
    for t,at,w in messages:
        ensure(0<=at<=t and len(w)==18 and all(isfinite(z) for z in w),'packet')
        local=simulator.assess(t,at,w,2,False)
        usable,target,reason=decide([local],2,False)
        answers.append((int(usable),target,reason))
        replay.append(','.join(map(str,[t,2,0,0,at,*w,'-'])))
    if compiled:
        result=subprocess.run([str(compiled),'1'],input='\n'.join(replay)+'\n',
                          text=True,capture_output=True,check=True,timeout=40)
        for x,y,raw in zip(messages,answers,result.stdout.splitlines(),strict=True):
            t,u,d,order=map(int,raw.split(',')[:4])
            ensure((t,u,d,order)==(x[0],y[0],y[1],y[1]),'different compiled command')
    return answers


def scores(rows):
    def measure(k):
        g=Counter()
        for v in rows:
            seen,truth=v[k],v['reference']
            g.update(agree=int(seen==truth),correct=int(seen==truth!=2),
                     extra=int(seen!=2==truth),wrong=int(seen!=2 and truth!=2 and seen!=truth),
                     missed=int(seen==2!=truth),quiet=int(seen==truth==2))
        ensure(g['agree']==g['correct']+g['quiet'] and len(rows)==g['agree']+
               g['extra']+g['wrong']+g['missed'],'poll outcomes')
        return dict(g)
    return dict(polls=len(rows),active=sum(v['reference']!=2 for v in rows),
        usable=sum(v['usable'] for v in rows),review=sum(v['review'] for v in rows),
        actual=measure('proposed'),with_veto=measure('reviewed'))


def replay(binary):
    matrix=read(HERE/'matrix.json')
    camera=DATA/'camera.csv'
    audit=read(HERE.parent/'vision/evidence/audit.json')['checks']['units02-holdout']
    ensure(fingerprint(PRED/'run.json')==audit['cache'],'CPU detection provenance')
    for code in ('src/OpticalPolicy.cs','dev/Trace.cs'):
        ensure(fingerprint(HERE/code)==matrix['code']['regional/sight/'+code],'compiled source changed')
    logs=defaultdict(list)
    for r in rows(camera):logs[r['clip']].append(r)
    estimates=[];summaries={};corpus={}
    pending={v['key']:v for v in read(PRED/'run.json')['captures']}
    for key,batch in sorted(logs.items()):
        stamp=pending.pop(key)
        shots=BASE/'corpus/camera'/key/'mount.csv'
        ensure(fingerprint(shots)==stamp['sha_mount'] and fingerprint(PRED/(key+'.npz'))==stamp['output'],
               'clock or prediction changed')
        times=[float(r['time']) for r in rows(shots)]
        ensure(all(times[j]<times[j+1] for j in range(len(times)-1)) and times[0]==0,'clock order')
        ensure(len(times)==len(batch)==stamp['frames']==896 and all((int(x['frame']),float(x['time']))==(i,times[i])
               for i,x in enumerate(batch)),'image samples')
        flags=[int(v['review']) for v in batch]
        ensure(sorted(flags)==flags and set(flags)<={0,1},'review latch')
        # Exposure times and image aggregates are the only inputs to this branch.
        sample=[];clock=[];alerts=[]
        for t in range(CADENCE,int(times[-1])+1,CADENCE):
            j=bisect_right(times,t)-1
            eye=tuple(single(batch[j][k]) for k in FIELDS[:-1])+(0.,)
            sample.append((t,times[j],eye))
            clock.append(j)
            alerts.append(flags[j])
        offers=votes(sample,binary)
        evidence=reference(key,times)
        measured=[]
        for (t,at,eye),idx in zip(sample,clock,strict=True):
            values=window(times,evidence,idx)
            ensure(all(isclose(a,b,abs_tol=1e-4) for a,b in zip(eye[:3],values[:3])),'coverage')
            measured.append((t,at,values))
        original=votes(measured,binary)
        subset=[]
        for i,((u,pick,state),(valid,want,why)) in enumerate(zip(offers,original,strict=True)):
            t,at,eye=sample[i]
            z=measured[i][2]
            ensure(u==valid,'availability')
            subset.append(dict(clip=key,t=t,frame=clock[i],received=at,usable=u,
                               proposed=pick,reference=want,review=alerts[i],
                               reviewed=2 if alerts[i] else pick,reason=state,ref_reason=why,
                               image_plus=int(eye[3]),image_minus=int(eye[10]),
                               physical_plus=int(z[3]),physical_minus=int(z[10])))
        estimates.extend(subset)
        summaries[key]=scores(subset)
        corpus[key]=fingerprint(BASE/'corpus/score'/key/'bodies.csv.gz')
    ensure(not pending and len(summaries)==10,'city inventory')
    trace=io.StringIO(newline='')
    output=csv.DictWriter(trace,fieldnames=list(estimates[0]),lineterminator='\n')
    output.writeheader();output.writerows(estimates)
    proof={f.name:fingerprint(f) for f in (Path(__file__),HERE/'shadow_plan.md',HERE/'shadow_camera.py',
           HERE/'ballots.py',HERE/'matrix.json',HERE.parent/'vision/line_watch.py',camera,PRED/'run.json')}
    return dict(files=proof,reference=corpus,clips=summaries,all=scores(estimates),
        bridge=scores([r for r in estimates if r['clip'] in ('dam03','dam05')]),
        images=sum(map(len,logs.values())),compiled_polls=2*len(estimates)),trace.getvalue().encode('ascii')


if __name__=='__main__':
    opt=argparse.ArgumentParser(description=__doc__)
    opt.add_argument('--write',action='store_true')
    opt.add_argument('--compiled',action='store_true',help='Also run the independent local C# executable')
    args=opt.parse_args()
    ensure(not args.write or args.compiled,'check C# first')
    result,rows0=replay(ROOT/'build/regional/sight/Trace.exe' if args.compiled else None)
    if args.write and not TABLE.is_file():
        with TABLE.open('xb') as f:f.write(rows0)
    ensure(rows0==TABLE.read_bytes(),'different decisions')
    result['files'][TABLE.name]=fingerprint(TABLE)
    if args.write and not PAPER.is_file():
        with PAPER.open('x',encoding='utf8',newline='\n') as f:
            json.dump(result,f,sort_keys=True,indent=2,allow_nan=False);f.write('\n')
    ensure(read(PAPER)==result,'changed report')
    print('All ten clips',result['all'])
    print('Two bridge clips',result['bridge'])
    if args.compiled:print('Verified',result['compiled_polls'],'compiled C# decisions')
