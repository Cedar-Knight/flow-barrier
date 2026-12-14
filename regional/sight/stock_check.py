"""Check every stock forecast independently against rendered car poses."""
from __future__ import annotations
from bisect import bisect_right
from collections import Counter, defaultdict
from itertools import groupby
from math import isfinite
from pathlib import Path
from statistics import mean
import argparse
import csv
import json
from io import StringIO
from replicate import HERE,DATA,read,rows,ensure,fingerprint,ints
from stock_trial import MATRIX,FIELDS,STATIONS,paths,plan


def ledger(home):
    trips=[r for r in rows(home/'trips.csv') if r['policy']=='tidal']
    ids=defaultdict(list)
    for tr in trips:
        slot,d,number,first,last=ints(tr,'vehicle direction id spawn retire')
        ids[slot,d].append((number,first,last))
    return ids, {int(r['id']) for r in trips}


def poses(base,selection):
    # Each view records a clock marker before enumerating visible and hidden
    # cars. Use only the evaluation camera at the western end. No pixel labels.
    records={}
    with (base/'evaluation-0.csv').open(encoding='utf-8-sig',newline='') as f:
        for number,part in groupby(csv.DictReader(f),lambda r:int(r['round'])):
            if number not in selection:continue
            ensure(number not in records,'round order')
            home=selection[number]
            slot_ids,expected=ledger(home)
            entered=set();left=set()
            last={};output={}
            counts=[[0,0],[0,0]]
            for frame,members in groupby(part,lambda r:int(r['frame'])):
                head=next(members)
                t=float(head['time'])
                ensure(frame==len(output) and head['vehicle']=='0' and t not in output,'clock marker')
                now={};direct=[0,0]
                for row in members:
                    v=int(row['vehicle'])
                    ensure(v>0 and v not in now and row['time']==head['time'],'render list')
                    x=float(row['x'])
                    if abs(x)>75:continue
                    hx=float(row['heading'])
                    ensure(abs(hx)>.75 and abs(float(row['z']))<8.75 and abs(float(row['y']))<3,'direction')
                    side=int(hx<0)
                    # Eastbound occupies [-31,41). Westbound occupies (-41,31].
                    if (-31<=x<41 if not side else -41<x<=31):direct[side]+=1
                    u=x*(1-2*side)
                    now[v]=side,u
                    if v not in last or last[v][0]!=side:continue
                    pre=last[v][1]
                    if not (pre<-31<=u or pre<41<=u):continue
                    which=[i for i,start,end in slot_ids[v,side] if start-32<=t<=end+12]
                    ensure(len(which)==1,'ambiguous crossing')
                    i=which[0]
                    if pre<-31<=u:
                        ensure(i not in entered,'repeated entry')
                        entered.add(i)
                        counts[side][0]+=1
                    if pre<41<=u:
                        ensure(i in entered and i not in left,'unpaired exit')
                        left.add(i)
                        counts[side][1]+=1
                previous=[a-b for a,b in counts]
                ensure(direct==previous,'observed stock violates conservation')
                ensure(frame or not any(direct),'occupied initially')
                output[t]=tuple((n,*flow) for n,flow in zip(direct,counts))
                last=now
            ensure(entered==left==expected and output and not any(x[0] for x in output[max(output)]),'incomplete physical section')
            records[number]=output
    ensure(records.keys()==selection.keys(),'missing pose series')
    return records


def replay(base,selected):
    stamps=defaultdict(list)
    with (base/'optical.csv').open(encoding='utf-8-sig',newline='') as f:
        for v in csv.DictReader(f):
            n,j,idx=ints(v,'round site frame')
            if n not in selected:continue
            t=float(v['t'])
            group=stamps[n,j]
            ensure(idx==len(group) and (idx==0 or group[-1][0]<t),'unexpected stream clock')
            valid=(float(v['model_ms'])>=0 and float(v['valid'])>=104 and float(v['gap'])<=21)
            group.append((t,ints(v,'pairs_f pairs_b'),valid))
    return stamps


def event_check(base,packets):
    # Test the overlapping-window inversion against an independent ledger
    # of all detected passages. Only block one has archived detector events.
    mirror=DATA/'readbacks'/base.name/'native'
    events=defaultdict(list)
    ensure(fingerprint(mirror/'counts.csv')==read(mirror/'metrics.json')['files']['counts.csv'],'event table')
    for row in rows(mirror/'counts.csv'):
        key=row['site']
        events[int(key[1:3]),int(key[4:]),int(row['sign']=='-1')].append(float(row['received']))
    checked=0
    for (num,j),stream in packets.items():
        for d in range(2):
            times=sorted(events[num,j,d])
            for t,w,_ in stream:
                ensure(w[d]==bisect_right(times,t)-bisect_right(times,t-128),'recognition time drift')
                checked+=1
    return checked


def recover(stream):
    # Advance a separate cursor to the beginning of the rolling interval.
    # The total immediately before the active part completes the prefix.
    total={};i=0;start=[0,0]
    for t,window,valid in stream:
        while i<len(stream) and stream[i][0]<=t-128:
            start=total[stream[i][0]][0];i+=1
        total[t]=((start[0]+window[0],start[1]+window[1]),valid)
    return total


def score_round(table,home,signal,truth,case,errors,counts,observed):
    n=case['size']
    logs=rows(home/'votes.csv')
    local=[recover(feed) for feed in signal]
    ensure(list(local[0])==list(truth),'different reference clocks')
    same=sorted(set.intersection(*(set(q) for q in local)))
    ensure(len(table)==82 and same,'full selection')
    grades=Counter();seen=0;end={}
    for ix in range(1,42):
        t=128*ix
        envelope=logs[ix]
        caps=[envelope[k+'_at'] for k in STATIONS[:n]]
        ensure(int(envelope['t'])==t,'delivery order')
        at=None
        if all(caps):
            ensure(all(float(cap)<=t and float(cap) in local[j] for j,cap in enumerate(caps)),'invalid bound')
            k=bisect_right(same,min(map(float,caps)))-1
            if k>=0 and same[k]>=t-28:at=same[k]
        accepted=at is not None
        grade='none' if not accepted else 'good' if all(q[at][1] for q in local) else 'partial'
        grades[grade]+=1
        for d,row in enumerate(table[2*(ix-1):2*ix]):
            ensure(ints(row,'poll direction')==(t,d) and row['method']==case['method'] and
                   row['profile']==case['profile'],'mislabeled prediction')
            observed.writerow([row['session'],row['round'],t,d,at,*(truth[at][d] if accepted else ('','',''))])
            if not accepted:
                ensure(row['quality'] in ('missing','stale','unaligned') and not row['shutter'] and
                       not any(row[k] for k in FIELDS),'forecast on unavailable data')
                continue
            ensure(at==float(row['shutter']) and row['quality']==grade,'wrong time or availability')
            a=local[d][at][0][d];b=local[1-d][at][0][d]
            ensure((a,b,a-b)==ints(row,'incoming outgoing signed'),'ambiguous count inversion')
            ensure(int(row['balance'])==max(0,a-b),'incorrect lower bound')
            seen+=1
            actual=truth[at][d][0]
            for subset in (['all','good'] if grade=='good' else ['all']):
                size=counts[subset]
                size.update(samples=1,cars=actual,negative=int(a<b))
                for field in ('signed',*FIELDS):
                    if n==2 and field in FIELDS[4:]:
                        ensure(not row[field],'unexpected interior measurement')
                        continue
                    delta=float(row[field])-actual
                    ensure(isfinite(delta),'nonfinite error')
                    errors[subset][field].append(delta)
                    end[subset,field,d]=delta
    ensure(seen==2*(41-grades['none']),'poll total')
    return grades,end


def check(until):
    data,output=paths(until)
    rows_by_run=defaultdict(list)
    for row in rows(data):rows_by_run[row['session'],int(row['round'])].append(row)
    header={}
    for f in (Path(__file__),HERE/'stock_plan.md',HERE/'stock.py',HERE/'stock_trial.py',MATRIX,data):
        header[f.name]=fingerprint(f)
    report=StringIO(newline='')
    observed=csv.writer(report,lineterminator='\n')
    observed.writerow('session round poll direction shutter stock entered left'.split())
    totals={};traces={};event_comparisons=0
    for method,size in [('ends',2),('array',5)]:
        count=defaultdict(Counter)
        errors=defaultdict(lambda:defaultdict(list))
        terminal=defaultdict(lambda:defaultdict(list))
        samples=trips=0
        grade=Counter()
        for job in plan(until):
            selected={i:case for i,case in enumerate(job['cases'],1) if case['size']==size}
            if not selected:continue
            name=job['name']
            base=DATA/name
            places={i:base/f"run-{i:02d}-{entry['profile']}" for i,entry in selected.items()}
            records=read(base/'verified.json')[name]
            summary=read(base/'shutter/summary.json')
            for leaf in ('evaluation-0.csv','optical.csv'):
                ensure(fingerprint(base/leaf)==summary['source'][leaf],'different exposure source')
            streams=replay(base,selected)
            if job['index']==1:event_comparisons+=event_check(base,streams)
            history=poses(base,places)
            for i,case in selected.items():
                digests=records['rounds'][i-1]['files']
                for file in ('votes','trips'):
                    ensure(fingerprint(places[i]/(file+'.csv'))==digests[file],'altered control input')
                group=rows_by_run.pop((name,i))
                r,tail=score_round(group,places[i],[streams[i,j] for j in range(size)],history[i],case,errors,count,observed)
                for (subject,k,d),v in tail.items():terminal[subject][k].append(v)
                grade.update(r)
                samples+=len(history[i])
                trips+=records['rounds'][i-1]['trips_per_arm']
                traces[name+'/'+str(i)]=dict(grades=r,frames=len(history[i]),trip_table=digests['trips'],
                        receipts=digests['votes'],source=summary['source']['evaluation-0.csv'],
                        messages=summary['source']['optical.csv'])
        ensure(sum(grade.values())==until*3*41 and trips==548*until,'sampled rounds')
        result=dict(availability=grade,truth_frames=samples,trips=trips)
        for subject in ('all','good'):
            bucket=dict(**count[subject],methods={})
            ensure(bucket['samples']==2*(grade['good']+(grade['partial'] if subject=='all' else 0)),'panel')
            for field,values in errors[subject].items():
                last=terminal[subject][field]
                ensure(len(values)==bucket['samples'] and len(last)==until*6,'scoring mismatch')
                bucket['methods'][field]=dict(bias=mean(values),mae=mean(map(abs,values)),
                    maximum=max(map(abs,values)),last=mean(map(abs,last)),last_n=len(last))
            result[subject]=bucket
        totals[method]=result
    ensure(not rows_by_run and len(traces)==6*until and event_comparisons>0,'run coverage')
    from hashlib import sha256
    reference=report.getvalue().encode('ascii')
    header['observations.csv']=sha256(reference).hexdigest()
    return dict(inputs=header,polls=6*41*until,reference_clocks=traces,methods=totals,counts_checked=event_comparisons),reference


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--until',type=int,choices=range(1,6),default=5)
    p.add_argument('--write',action='store_true')
    opt=p.parse_args()
    result,reference=check(opt.until)
    outfile=paths(opt.until)[1]
    census=outfile.with_name('observations.csv')
    if opt.write and not census.exists():
        with census.open('xb') as f:f.write(reference)
    ensure(census.read_bytes()==reference,'rendered stock differs')
    if opt.write and not outfile.exists():
        with outfile.open('x',encoding='utf-8',newline='\n') as f:
            json.dump(result,f,sort_keys=True,allow_nan=False,indent=2);f.write('\n')
    ensure(read(outfile)==result,'result differs')
    for name,rig in result['methods'].items():
        print(name,dict(rig['availability']),rig['trips'],'trips',rig['all']['negative'],'negative estimates')
        for label in ('all','good'):
            print(label,rig[label]['samples'],{k:round(v['mae'],3) for k,v in rig[label]['methods'].items()})
    print('Verified',result['counts_checked'],'intervals against detector events')


if __name__=='__main__':main()
