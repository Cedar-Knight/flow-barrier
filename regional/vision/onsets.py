"""Supplementary timing diagnostics on the frozen, 256-tick city advisories.

One episode is a maximal run of the same non-zero reference vote in a
single clip. The first matching observation must arrive within that run.
A vote already active in the previous bin is flagged separately. These
are demand episodes. No incident start time is inferred from them.
"""
from collections import defaultdict
from statistics import median
from pathlib import Path
import argparse
from describe import WORK,HERE,read,rows,digest,check,write_table
from records import to_json


def episodes(folder):
    by_key=defaultdict(list)
    for r in rows(folder/'intervals.csv'):
        if int(r['sign'])==1:
            by_key[r['key']].append((int(r['end']),int(r['vote']),int(r['est_vote'])))
    result=[];flat=set()
    for key,v in sorted(by_key.items()):
        sequence=sorted(v)
        check([q[0] for q in sequence]==[256*(i+1) for i in range(len(sequence))],'missing interval')
        for i,(end,truth,seen) in enumerate(sequence):
            if not truth:
                if seen:flat.add((key,end))
                continue
            if i and sequence[i-1][1]==truth:continue
            j=i+1
            while j<len(sequence) and sequence[j][1]==truth:j+=1
            hit=next((t for t,_,est in sequence[i:j] if est==truth),None)
            result.append(dict(key=key,start=end,last=sequence[j-1][0],direction=truth,length=j-i,
                         left_censored=int(i==0),right_censored=int(j==len(v)),
                         already_active=int(i>0 and sequence[i-1][2]==truth),
                         found=int(hit is not None),delay=None if hit is None else hit-end))
    return result,len(flat)


def totals(items):
    lags=[r['delay'] for r in items if r['found']]
    return dict(n=len(items),matched=len(lags),missed=len(items)-len(lags),instant=lags.count(0),
         delayed=sum(k>0 for k in lags),median_ticks=median(lags) if lags else None,
         already_active=sum(r['already_active'] for r in items),left=sum(r['left_censored'] for r in items),
         right=sum(r['right_censored'] for r in items))


def write(path):
    checked=read(path/'audit.json')
    trials=[]; summary={};ref={}
    for tag,info in checked['checks'].items():
        folder=WORK/'evaluation'/tag
        base=folder/'metrics.json'
        check(digest(base)==info['sha256'],'evaluation changed')
        split=read(base)['split']
        rr,spurious=episodes(folder)
        check(spurious==info['totals']['spurious_actions'] and
              sum(r['length'] for r in rr)==info['totals']['actions'],'episode coverage')
        actual=[(v['key'],v['start'],v['last'],v['direction']) for v in rr]
        check(actual==ref.setdefault(split,actual),'reference episodes differ')
        trials.extend(dict(trial=tag,split=split,**v) for v in rr)
        summary[tag]=dict(all=totals(rr),spurious_ticks=spurious,
                   complete=totals([v for v in rr if not v['left_censored'] and not v['right_censored']]))
    write_table(path/'episodes.csv',trials)
    to_json(path/'onsets.json',dict(trials=summary,interval_ticks=256,episodes=digest(path/'episodes.csv'),
              code=digest(Path(__file__)),audit=digest(path/'audit.json')))
    for k,v in summary.items():print(k,v['all'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('path',type=Path)
    write(p.parse_args().path)
