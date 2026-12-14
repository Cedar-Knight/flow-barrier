"""Paired request timelines and supplemental audits, independent of the scorer.

Each row is one complete simultaneous comparison. The viewer uses these
discrete event times directly, without assumed FPS, smoothing or interpolation.
The five seed blocks and the primary estimands are fixed in matrix.json.
"""
from __future__ import annotations
import argparse
from collections import Counter,defaultdict
from hashlib import sha256
from itertools import accumulate
import json
from math import ceil,isfinite
from pathlib import Path
from statistics import median
from replicate import (HERE,DATA,ROOT,ARMS,METHODS,PROFILES,CHANGES,ensure,ints,read,
                       rows,close,fingerprint,check_pair)

HEAD=HERE/'evidence'
PLAN=HERE/'matrix.json'
PEAK_END=3072
DRAIN_END=5376
TIMES='request admit spawn finish'
DELTA=('volume','count','stock','estimated_stock','queue','estimated_queue')


def measure(records):
    n=len(records)
    waits=Counter()
    spans=[];entry=0;wait=0;onroad=0;ready=0
    finished=0;mid=0;events=[]
    for r in sorted(records,key=lambda q:int(q['id'])):
        a,b,c,d=ints(r,TIMES)
        spans.append(d-a)
        waits[a]+=1;waits[b]-=1
        entry+=c-a;wait+=b-a;onroad+=d-c;ready+=c-b
        finished+=d<=PEAK_END;mid+=int(r['center'])<=PEAK_END
        events.append([a,b,c,d,int(r['direction'])])
    series=queue_events(events)
    ensure(max(series)==max(accumulate(waits[t] for t in sorted(waits))),'peak queue disagreement')
    ensure(sum(series)==wait and entry==ready+wait and sum(spans)==entry+onroad,'queue integral')
    return dict(n=n,events=events,frames=sum(spans),queue_time=wait,entry=entry,spawn=ready,travel=onroad,
            first_peak=series.index(max(series)),peak=max(series),finished_at_peak=finished,
            passed_at_peak=mid,p95=sorted(spans)[ceil(.95*n)-1],median=median(spans),last=max(a[3] for a in events))


def queue_events(events,end=None):
    if not end:end=max(b for a,b,*z in events)
    diff=[0]*(end+1)
    for ev in events:
        a,b=ev[:2]
        if a<=end:diff[a]+=1
        if b<=end:diff[b]-=1
    return list(accumulate(diff))


def comparisons(arms):
    faster=same=slower=0;gains=[];ways=[[],[]]
    for a,b in zip(arms[0]['events'],arms[1]['events'],strict=True):
        ensure(a[0]==b[0] and a[4]==b[4],'different trip')
        delta=a[3]-b[3]
        gains.append(delta);ways[a[4]].append(delta)
        faster+=delta>0;same+=delta==0;slower+=delta<0
    ensure(sum(gains)==arms[0]['frames']-arms[1]['frames'],'unpaired differences')
    return dict(faster=faster,same=same,slower=slower,best=max(gains),worst=min(gains),
                delta_in=sum(ways[0]),delta_out=sum(ways[1]))


def replay_row(sensors,metrics,commands,choices):
    sums=Counter()
    for q in metrics:
        s=int(q['site'])
        ensure(0<=s<sensors and 0<=int(q['direction'])<2,'location')
        t=int(q['time']);shutter=float(q['shutter'])
        ensure(isfinite(shutter) and 0<=shutter<=t and t%128==0,'lookahead')
        volume,pred,stock,est,queue,qhat=[float(q[k]) for k in DELTA]
        ensure(all(isfinite(x) and x>=-1e-5 for x in (volume,pred,stock,est,queue,qhat)),'window values')
        sums.update(windows=1,volume=volume,predicted=pred,volume_abs=abs(volume-pred),
                    stock_abs=abs(stock-est),queue_abs=abs(queue-qhat),valid=int(q['usable']))
    trail=[]
    for a,b in zip(commands,choices,strict=True):
        t,w,truth,est=ints(a,'t width truth live')
        ensure((t,w,est)==ints(b,'frame width policy') and a['source']==b['source']
               and a['live_usable']==b['usable'],'different command')
        include=0<t<DRAIN_END and b['source']=='sensor'
        ensure(int(a['include'])==int(include),'decision subset')
        if not include:continue
        valid=a['truth_usable']==a['live_usable']=='1'
        matched=truth==est
        sums.update(trials=1,agreed=int(matched),changes=int(truth!=w),
                    matched=int(truth!=w and matched),requests=int(est!=w),
                    correct=int(est!=w and matched),both_usable=int(valid),
                    observable_changes=int(valid and truth!=w),observable_hits=int(valid and truth!=w and matched),
                    available_agreement=int(valid and matched),reverse=int(truth!=w and est!=w and not matched))
        if not matched:trail.append([t,w,truth,est])
    return dict(sums),trail


def group(records):
    out=defaultdict(list)
    for r in records:out[int(r['round'])].append(r)
    return out


def session(job):
    path=DATA/job['name']
    stamp=read(path/'provenance.json')
    ensure(stamp['plan']==fingerprint(PLAN) and stamp['build']==fingerprint(path/'build-id.csv'),'native plan drift')
    audited=read(path/'verified.json')[job['name']]
    camera=job['design']!='counters'
    if camera:
        cache=path/'shutter'
        summary=read(cache/'summary.json')
        for sources,folder in [('files',cache),('source',path)]:
            for file,sha in summary[sources].items():ensure(sha==fingerprint(folder/file),'shutter source')
        metrics=group(rows(cache/'windows.csv'))
        commands=group(rows(cache/'commands.csv'))
    trials=[]
    for i,(case,note) in enumerate(zip(job['cases'],audited['rounds'],strict=True),1):
        p=case['profile'];m=case['method'];s=case['size']
        h=path/f'run-{i:02d}-{p}'
        for file,sha in note['files'].items():ensure(sha==fingerprint(h/(file+'.csv')),'game file drift')
        ensure((i,p,s)==(note['number'],note['profile'],note['sites']),'case order')
        pair=check_pair(h,p)
        tape=rows(h/'trips.csv')
        arms=[measure([r for r in tape if r['policy']==arm]) for arm in ARMS]
        for data,key,peak in zip(arms,('before','after'),('q0','q1'),strict=True):
            ensure(data['frames']==pair[key] and data['peak']==pair[peak],'reconstruction')
        moves=[list(ints(r,' '.join(CHANGES))) for r in rows(h/'changes.csv')]
        ensure(moves==note['loans'] and pair['tape']==note['tape'],'lane or request record')
        trace=rows(h/'decisions.csv')
        angle=max([float(v['max_bend']) for v in rows(h/'motion.csv')] or [0.])
        progress=sum(int(q['moving'])==0 and int(q['usable']) for q in trace if 0<int(q['frame'])<DRAIN_END)
        sample=dict(session=path.name,index=i,method=m,profile=p,block=job['index'],seed=job['seed'],sensors=s,
                    slot=job['slot'] if s==1 else None,uses=pair['uses'],moves=moves,directions=arms,
                    open_observations=progress,max_bend=angle,gain=1-pair['after']/pair['before'],end=note['last'],
                    opposite_p95=pair.get('p95'),tape=pair['tape'],**comparisons(arms))
        if camera:
            counts,trail=replay_row(s,metrics[i],commands[i],trace)
            expect=summary['rounds'][str(i)]
            for k,v in counts.items():
                if k in expect:close(v,expect[k],k)
            ensure(len(trail)==counts['trials']-counts['agreed'],'disagreements')
            sample.update(camera=counts,mismatches=trail,packets=note['packets'],seen=note['valid_rgb'])
        trials.append(sample)
    return trials


def summary(cases):
    tally=lambda k:sum(r[k] for r in cases)
    paired=tuple(zip(*(r['directions'] for r in cases),strict=True))
    groups=[]
    for entries in paired:
        groups.append({k:sum(a[k] for a in entries) for k in
                       ('n','frames','queue_time','spawn','entry','travel','finished_at_peak','passed_at_peak')})
    allmoves=[v for r in cases for v in r['moves']]
    spans=[v[5]-v[2] for v in allmoves];clears=[v[3]-v[2] for v in allmoves]
    total=groups[0]['n']
    stats=dict(n=total,cases=len(cases),directions=groups,swaps=len(allmoves),uses=tally('uses'),
               saved=1-groups[1]['frames']/groups[0]['frames'],clear=clears,closure=spans,
               best=max(r['best'] for r in cases),worst=min(r['worst'] for r in cases),
               max_bend=max(r['max_bend'] for r in cases),
               **{k:tally(k) for k in ('faster','same','slower','delta_in','delta_out')})
    ensure(stats['faster']+stats['same']+stats['slower']==total,'trip differences')
    for k in ('queue_time','spawn','entry','travel'):
        stats[k+'_saved']=(groups[0][k]-groups[1][k])/total
    if 'camera' in cases[0]:
        bins=Counter()
        for q in cases:bins.update(q['camera'])
        stats.update(camera=dict(bins),seen=tally('seen'),packets=tally('packets'))
    return stats


def data(jobs):
    entries=[];tape={}
    for job in jobs:
        for r in session(job):
            k=(r['block'],r['profile'])
            ensure(tape.setdefault(k,r['tape'])==r['tape'],'unpaired sessions')
            entries.append(r)
    return entries


def combine(entries,results):
    tables={}
    for label,profiles in [('Peaks',PROFILES[:2]),('Balanced',['Balanced']),('All',PROFILES)]:
        bucket={}
        for method in METHODS:
            pack=[p for p in entries if p['method']==method and p['profile'] in profiles]
            current=summary(pack)
            primary=results[label]['methods'][method]
            ensure(current['n']==primary['n'] and current['swaps']==primary['swaps'] and
                   current['uses']==primary['borrowed'],'different sample')
            close(current['saved'],primary['saving'],'time saved')
            for k in ('entry','travel'):close(current[k+'_saved'],primary[k+'_change'],k)
            if 'camera' in current:
                stats=primary['optical']
                for k,v in current['camera'].items():
                    if k in stats:close(v,stats[k],method+' '+k)
                ensure(current['packets']==stats['frames'],'exposures')
            bucket[method]=current
        tables[label]=bucket
    return tables


def pack(selected=None):
    plan=read(PLAN)
    if selected:
        jobs=[j for j in plan['jobs'] if j['name'] in selected]
        ensure(len(jobs)==len(selected),'unknown session')
        return data(jobs),None
    native=read(HEAD/'results.json')
    ensure(native['matrix']==fingerprint(PLAN),'matrix drift')
    for job in plan['jobs']:
        h=DATA/job['name'];ref=native['sessions'][job['name']]
        for file in ('verified','provenance'):
            ensure(ref[file]==fingerprint(h/(file+'.json')),'different validation')
        if ref['shutter']:ensure(ref['shutter']==fingerprint(h/'shutter/summary.json'),'window scores')
    entries=data(plan['jobs'])
    result=combine(entries,native['methods'])
    return entries,dict(tables=result,source=fingerprint(HEAD/'results.json'),code=fingerprint(Path(__file__)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--session',nargs='+')
    p.add_argument('--write',action='store_true')
    opt=p.parse_args()
    records,supplement=pack(opt.session)
    ensure(not opt.write or not opt.session,'only the full set may be released')
    if supplement:
        dest=HEAD/'accounting.json'
        if opt.write and not dest.exists():
            with dest.open('x',encoding='ascii',newline='\n') as f:
                json.dump(supplement,f,sort_keys=True,indent=2,allow_nan=False);f.write('\n')
        ensure(read(dest)==supplement,'paired data drift')
        for key,stats in supplement['tables']['Peaks'].items():
            print(key,stats['faster'],stats['same'],stats['slower'],'faster / tied / slower, waiting time saved',round(stats['queue_time_saved'],3))
    print('Verified',len(records),'paired time series and',sum(r['directions'][0]['n'] for r in records),'requests per arm')


if __name__=='__main__':main()
