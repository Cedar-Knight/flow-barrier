"""Independent frozen-reference audit for the width-only replay."""
from __future__ import annotations
import argparse
from bisect import bisect_right
from collections import Counter
import csv
import io
import gzip
from statistics import mean,median
import sys
from plan_road import ROOT,REG,BASE,HERE,PROBE,LAST,OUT,PLAN,records,ensure,read,digest,encode,put,frozen
from judge import policy,table,FIELDS,single
from recheck import confirm_pair

NAMES=('base','road','ref')


def summary(ledger):
    result=dict(polls=len(ledger),active=sum(k['ref']!=2 for k in ledger),
                usable=sum(k['usable'] for k in ledger))
    for k in NAMES[:2]:
        score=policy.scores([dict(proposed=r[k],reference=r['ref'],usable=r['usable'],
                              review=0,reviewed=r[k]) for r in ledger])['actual']
        for var in ('stock','pairs'):
            errs=[abs(r[k+'_'+var+'_'+d]-r['ref_'+var+'_'+d]) for r in ledger for d in ('f','b')]
            score[var+'_mae']=mean(errs)
            score[var+'_absolute']=sum(errs)
        result[k]=score
    return result


def recount(base,clip,rows,compiled):
    policy.BASE=base
    raw=[]
    times=[float(v['time']) for v in rows]
    ensure(len(times)==512 and times==[float(r['time']) for r in records(base/'corpus/camera'/clip/'mount.csv')],'shutter')
    for i,r in enumerate(rows):
        ensure(int(r['frame'])==i,'frame order')
        raw.append([tuple(single(r[k+'_'+f]) for f in FIELDS[:-1])+(0.,) for k in NAMES[:2]])
    target=policy.reference(clip,times)
    decisions=[]
    calls=[[],[],[]]
    for tick in range(128,int(times[-1])+1,128):
        j=bisect_right(times,tick)-1
        row=dict(clip=clip,t=tick,frame=j,stamp=times[j])
        signals=[*raw[j],policy.window(times,target,j)]
        for name,obs,queue in zip(NAMES,signals,calls,strict=True):
            ensure(all(abs(x-y)<1e-4 for x,y in zip(obs[:3],signals[2][:3])),'unequal coverage')
            for f in ('stock_f','stock_b','pairs_f','pairs_b'):
                row[name+'_'+f]=obs[FIELDS.index(f)]
            queue.append((tick,times[j],obs))
        decisions.append(row)
    for name,sequence in zip(NAMES,calls,strict=True):
        for row,(ok,choice,_) in zip(decisions,policy.votes(sequence,compiled),strict=True):
            ensure(row.setdefault('usable',ok)==ok,'poll eligibility')
            row[name]=choice
    return decisions


def repeats(area,rows):
    if area!='confirm':return
    original=records(REG/'confirm/evidence/polls.csv')
    ensure(len(original)==len(rows),'prior poll count')
    for r,t in zip(rows,original,strict=True):
        ensure(all(str(r[f])==t[f] for f in ('clip','t','frame','base','ref','usable')),'prior votes')
        for k in ('base','ref'):
            for d in ('f','b'):
                ensure(abs(r[k+'_stock_'+d]-float(t[k+'_'+d]))<1e-6,'prior stock')

def inspect(area,name,binary,write):
    if area=='curb':
        cfg=frozen()
        import census
        census.RANK=HERE/'positions.csv'
        census.locked=frozen
        ensure(census.reproduce(PROBE)==read(OUT/'selection.json')['survey'],'survey error')
    else:cfg=read(REG/area/'layout.json')
    base=BASE/area/name
    corpus=base/'corpus'
    audit=read(corpus/'audit'/(name+'.json'))
    evidence=OUT/(area+'-camera.csv')
    signals=records(evidence)
    cache=read(base/'predictions/run.json')
    plan=REG/area/'layout.json'
    ensure(audit['layout']==digest(plan) and audit['inventory']==digest(corpus/'digests.csv'),'layout changed')
    ensure(cache['model']==cfg['weights'] and cache['device']==cfg['device'],'wrong detector')
    ensure(all(digest(REG/'vision'/k)==v for k,v in cache['code'].items()),'model source drift')
    lookup={w['key']:w for w in cache['captures']}
    ensure(len(lookup)==6 and len(signals)==3072,'coverage')
    sites={}
    sides={'high':[],'low':[]}
    result=[]
    for p in cfg['pairs']:
        confirm_pair(corpus,p,audit['snapshot'][p['id']])
        for h in sides:
            key=p[h]
            data=lookup[key]
            src=corpus/'score'/key
            sealed=read(src/'summary.json')
            ensure(data['sha_mount']==digest(corpus/'camera'/key/'mount.csv') and
               data['output']==digest(base/'predictions'/(key+'.npz')) and data['sha_rgb']==sealed['sha_rgb'],'feed inputs')
            ensure(all(digest(src/k)==v for k,v in sealed['files'].items()),'body table')
            batch=[r for r in signals if r['clip']==key]
            local=recount(base,key,batch,binary)
            t=[float(v['time']) for v in batch]
            with gzip.open(src/'bodies.csv.gz','rt') as f:
                parked=[r for r in csv.DictReader(f) if r['role']=='2' and abs(float(r['x']))<=8.75
                    and 14<=float(r['z'])<40 and abs(float(r['y']))<3]
            records_at_site=records(src/'audit.csv')
            stations=[float(r['rain']) for r in records_at_site]
            sites[key]=dict(segment=p['segment'],**summary(local),gap=median(b-a for a,b in zip(t,t[1:])),
                parking_samples=len(parked),parking_frames=len({r['frame'] for r in parked}),
                night=sum(r['day']=='0' for r in records_at_site),rain=[min(stations),max(stations)])
            result.extend(local)
            sides[h].extend(local)
    if area=='confirm':
        # Preserve original batch order for strict identity with earlier tables.
        order={r['clip']:i for i,r in enumerate(records(REG/'confirm/evidence/polls.csv'))}
        result.sort(key=lambda r:(order[r['clip']],r['t']))
    repeats(area,result)
    earlier={r['rgb_sha256'] for r in records(REG/'vision/evidence/frames.csv')}
    for group,run in [('bridge','looking01'),('confirm','sunny01')]:
        if group==area:continue
        earlier.update(r['sha256'] for r in records(BASE/group/run/'corpus/digests.csv'))
    frames=records(corpus/'digests.csv')
    ensure(len(frames)==3072,'clip coverage')
    target=OUT/(area+'-polls.csv')
    log=table(result)
    if write:put(target,log)
    ensure(target.read_bytes()==log.encode('ascii'),'poll drift')
    return dict(name=name,layout=digest(plan),images=len(frames),overlap=sum(v['sha256'] in earlier for v in frames),
                camera=digest(evidence),polls=digest(target),sites=sites,summary={h:summary(v) for h,v in sides.items()},
                compiled=3*len(result),audit=digest(corpus/'audit'/(name+'.json')))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('city',choices=['curb','confirm'])
    p.add_argument('--write',action='store_true')
    p.add_argument('--compiled',action='store_true')
    p.add_argument('--name',default='hill01')
    a=p.parse_args()
    ensure(a.name.isalnum(),'run id')
    name=a.name if a.city=='curb' else 'sunny01'
    ensure(not a.write or a.compiled,'C# checks required')
    result=inspect(a.city,name,BASE/'sight/Trace.exe' if a.compiled else None,a.write)
    file=OUT/(a.city+'.json')
    if a.write:put(file,encode(result))
    ensure(read(file)==result,'changed data')
    for key,v in result['summary'].items():print(a.city,key,v)
