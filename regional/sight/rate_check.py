"""Recheck frame budgets, causal polls and maximum one-to-one event matches.

Requires only the Python standard library. The original tracker can also
be run from the detector archives with sampling.py and the mod runtime.
"""
from __future__ import annotations
import argparse
from bisect import bisect_left,bisect_right
from collections import Counter,defaultdict
from math import isfinite
from pathlib import Path
import json
from ballots import SITES
from replicate import HERE,DATA,ensure,read,rows,ints,fingerprint
from replay_check import CONFIRMED,groups,inspect_wire,stamped

OUT=HERE/'field_rate'
MODES=('all','even','odd','quiet','idle')
SUMMARY=OUT/'outcome.json'


def by_key(table,key):
    result=defaultdict(list)
    for r in table:result[key(r)].append(r)
    return result


def best_pairs(ref,events):
    # Independent augmenting paths, without using the assigned matches.
    pos=sorted((float(row['stop']),i) for i,row in enumerate(ref))
    ends=[u for u,i in pos]
    graph=[];used=set()
    for j,item in enumerate(events):
        ensure(int(item['event'])==j and abs(int(item['sign']))==1,'event number')
        t,x=float(item['stop']),float(item['x'])
        ensure(isfinite(t) and isfinite(x),'invalid event')
        eligible={i for _,i in pos[bisect_left(ends,t-12-1e-9):bisect_right(ends,t+12+1e-9)]
                  if item['sign']==ref[i]['sign'] and abs(float(ref[i]['stop'])-t)<=12
                  and abs(float(ref[i]['x'])-x)<=2.25}
        graph.append(eligible)
        if item['linked']:
            k=int(item['linked'])
            ensure(k in eligible and k not in used,'mismatched direction, place, clock or reuse')
            used.add(k)
    owner={}
    def claim(j,visited):
        for x in graph[j]:
            if x in visited:continue
            visited.add(x)
            if x not in owner or claim(owner[x],visited):
                owner[x]=j
                return True
        return False
    for j in range(len(events)):claim(j,set())
    ensure(len(used)==len(owner),'missed a valid match')
    return len(used)


def verify_feed(row,cap,truth,events,moments):
    n,m,r,p,h=ints(row,'eligible retained reference predicted matched')
    sent=list(map(int,row['indices'].split()))
    ensure(n==cap['frames']==len(moments) and m==len(sent) and sent==sorted(set(sent)) and
           min(sent)>=0 and max(sent)<n and r==len(truth) and p==len(events),'sample membership')
    mode=row['mode']
    if mode in ('quiet','idle'):
        keep=set(sent)
        for j in range(n):
            if j not in keep:
                ensure(j>=2 and j-1 in keep and moments[j]-moments[j-1]<=8,'unsafe skip distance')
    else:
        expect=range(1 if mode=='odd' else 0,n,1 if mode=='all' else 2)
        ensure(list(expect)==sent,'sampling phase')
    ensure(h==best_pairs(truth,events),'matching')
    if mode=='all':
        ensure(h==sum(bool(x['matched']) for x in truth),'reference match count')
        for z in events:
            if z['linked']:ensure(truth[int(z['linked'])]['matched']==z['event'],'event link changed')
    return [moments[j] for j in sent],Counter(eligible=n,retained=m,true=r,proposals=p,matched=h,streams=1)


def review_polls(polls,stamps,table,boundary,observed):
    result=Counter()
    ensure(len(polls)==42,'poll schedule')
    for i,row in enumerate(polls):
        t,width,busy,score,ok,plan,reference,live=ints(row,'t width busy include usable split physical live')
        t0,actual,closed,ready,called=ints(table[i],'frame width moving usable policy')
        ensure(t==i*128==t0==int(boundary[i]['t']) and width==actual and busy==closed,'recorded road')
        ensure((t,score,reference,live)==ints(observed[i],'t include truth live') and
               plan in (1,2,3) and abs(width-plan)<=1 and ok in (0,1),'poll reference')
        ensure(score==int(bool(t and not busy)) and live==called,'different scoring rule')
        if row['mode']=='all':ensure((ok,plan)==(ready,called),'original poll')
        complete=True
        for j,key in enumerate(SITES):
            cap=boundary[i][key+'_at']
            sent=stamps[j] if j<len(stamps) else []
            k=bisect_right(sent,float(cap))-1 if cap else -1
            if k<0:
                ensure(not row[key],'unsent output')
                if j<len(stamps):complete=False
            else:ensure(float(row[key])==sent[k]<=float(cap)<=t,'post-hoc delivery')
        if busy or not ok:ensure(plan==width,'invalid action')
        if len(stamps)<5 and not complete:ensure(not ok,'short rig delivery')
        if not score:continue
        result.update(open_polls=1,usable=ok,agreed=int(reference==plan),changed_from_live=int(live!=plan),
                      wanted=int(reference!=width),suggested=int(plan!=width),correct=int(reference==plan!=width),
                      wrong=int(reference!=width and plan!=width and reference!=plan))
    return result


def optics_check(plan):
    root=HERE.parent/'vision'
    lock=root/'locked.json'
    ensure(fingerprint(lock)==plan['camera_lock'],'different detector lock')
    reference=read(lock)
    ensure(reference['choice']==plan['model']=='units02','selected detector')
    for name in ('tracking.py','worker.py','frames.py','optics.py','detect.py'):
        ensure(fingerprint(root/name)==reference['source'][name],'optical source '+name)


def verify():
    plan=read(HERE/'matrix.json')
    optics_check(plan)
    def read_all(file):
        return rows(OUT/file)+rows(OUT/('idle-'+file))
    feeds=read_all('feeds.csv')
    events=read_all('events.csv')
    polls=read_all('polls.csv')
    def sequence(row):
        return row['session'],int(row['round']),row['mode']
    def idx(row):
        return sequence(row)+(int(row['site']),)
    lists=by_key(feeds,idx);measured=by_key(events,idx);votes=by_key(polls,sequence)
    totals={};inputs={}
    def record(h):
        inputs[h.relative_to(HERE.parents[1]).as_posix()]=fingerprint(h)
    for path in (Path(__file__),HERE/'sampling.py',HERE/'matrix.json',HERE/'ballots.py',
                 HERE/'replay_check.py',HERE.parent/'vision/locked.json',*sorted(OUT.glob('*.csv'))):record(path)
    for name in CONFIRMED:
        job=next(j for j in plan['jobs'] if j['name']==name)
        base=DATA/name
        mirror=DATA/'readbacks'/name
        proof=read(base/'proof.json')
        clips=inspect_wire(base,proof,mirror,plan)
        for f in (base/'proof.json',mirror/'native/metrics.json',base/'shutter/summary.json',mirror/'units02/run.json'):
            record(f)
        stamped(mirror/'native',read(mirror/'native/metrics.json'))
        stamped(base/'shutter',read(base/'shutter/summary.json'))
        ref=groups(mirror/'native/reference.csv','site')
        ground=groups(base/'shutter/commands.csv','round')
        for key,meta in clips.items():
            ensure(meta['output']==fingerprint(mirror/'units02'/(key+'.npz')),'different model capture')
        for num,case in enumerate(job['cases'],1):
            run=base/f"run-{num:02d}-{case['profile']}"
            table=rows(run/'decisions.csv');cutoffs=rows(run/'votes.csv')
            record(run/'decisions.csv');record(run/'votes.csv')
            for mode in MODES:
                seq=name,num,mode
                valid=[]
                counts=Counter(trials=1)
                for j in range(case['size']):
                    k=seq+(j,)
                    unit,=lists.pop(k)
                    hits=measured.pop(k,[])
                    key=f'r{num:02d}s{j}'
                    clock=[float(m['time']) for m in rows(mirror/'camera'/key/'mount.csv')]
                    ticks,score=verify_feed(unit,clips[key],ref[key],hits,clock)
                    valid.append(ticks)
                    counts.update(score)
                    ensure(all(x['profile']==case['profile'] and x['method']==case['method']
                               for x in [unit,*hits,*votes[seq]]),'composition')
                counts.update(review_polls(votes.pop(seq),valid,table,cutoffs,ground[str(num)]))
                for prefix in ['pooled',case['method']]:
                    totals.setdefault(prefix,{}).setdefault(mode,Counter()).update(counts)
    ensure(not lists and not measured and not votes,'unexpected records')
    for rig,methods in totals.items():
        primary=methods['all']
        ensure(primary['changed_from_live']==0,'invalid reference')
        for cmp in methods.values():
            for key in ['eligible','true','open_polls','wanted','trials','streams']:
                ensure(cmp[key]==primary[key],'different test conditions')
            cmp.update(extras=cmp['proposals']-cmp['matched'],misses=cmp['true']-cmp['matched'],
                       extra_calls=cmp['suggested']-cmp['correct'],missed_calls=cmp['wanted']-cmp['correct'])
    one=totals['pooled']['all']
    ensure((one['trials'],one['streams'],one['eligible'],one['true'],one['matched'])==
           (12,27,19203,4932,4224),'raw optical census')
    return dict(inputs=inputs,groups=totals)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true')
    a=p.parse_args()
    report=verify()
    if a.write and not SUMMARY.exists():
        with SUMMARY.open('x',encoding='utf-8',newline='\n') as f:
            json.dump(report,f,sort_keys=True,indent=2,allow_nan=False);f.write('\n')
    ensure(report==read(SUMMARY),'budget records changed')
    for mode,d in report['groups']['pooled'].items():
        print(mode,d['retained'],'calls',d['matched'],'passages',d['usable'],'usable of',d['open_polls'],
              'open polls',d['correct'],'hits of',d['wanted'],'wanted changes,',d['extra_calls'],'extra')


if __name__=='__main__':main()
