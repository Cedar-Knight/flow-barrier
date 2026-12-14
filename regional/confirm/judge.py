"""Recalculate all new-map comparisons from exported numerical data."""
from __future__ import annotations
import argparse
from collections import defaultdict,Counter
from bisect import bisect_right
import csv
import io
import sys
import json
from statistics import mean
from trial import REG,HERE,ROOT,WORK,PLAN,OUTPUT,read,digest,locked,ensure,records,encode,put
import recheck as lens
sys.path.insert(0,str(REG/'sight'))
import shadow_check as policy
from direction_check import compare
from ballots import FIELDS,single


def replay(base,key,signal,compiled,count=512):
    # Use two measurements with the same total stock and same passage counts.
    times=[float(d['time']) for d in signal]
    clocks=records(base/'corpus/camera'/key/'mount.csv')
    ensure(times==[float(d['time']) for d in clocks] and len(times)==count,'recorded clocks')
    previous=0
    streams=[]
    for i,row in enumerate(signal):
        ensure(int(row['frame'])==i and int(row['edits'])>=previous,'edit count')
        previous=int(row['edits'])
        pair=[tuple(single(row[k+'_'+name]) for name in FIELDS[:-1])+(0.,) for k in ('base','slow')]
        a,b=pair
        ensure(a[:6]==b[:6] and a[10:13]==b[10:13],'crossing changed')
        for attr in (0,1,2):
            def total(record):
                return sum(record[j]*(record[j+attr] if attr else 1) for j in (6,13))
            ensure(abs(total(a)-total(b))<1e-4,'stock or speed changed')
        streams.append(pair)
    # Reference creation happens only in this offline evaluation process.
    policy.BASE=base
    actual=policy.reference(key,times)
    polls=[]
    logs=[[],[],[]]
    names=('base','slow','ref')
    for t in range(128,int(times[-1])+1,128):
        j=bisect_right(times,t)-1
        d=dict(clip=key,t=t,frame=j,stamp=times[j])
        triple=(*streams[j],policy.window(times,actual,j))
        for i,(log,name,obs) in enumerate(zip(logs,names,triple,strict=True)):
            ensure(all(abs(x-y)<1e-4 for x,y in zip(obs[:3],triple[-1][:3])),'different coverage')
            d[name+'_f'],d[name+'_b']=obs[6],obs[13]
            log.append((t,times[j],obs))
        polls.append(d)
    for k,calls in zip(names,logs,strict=True):
        for d,(valid,choice,why) in zip(polls,policy.votes(calls,compiled),strict=True):
            ensure(d.setdefault('usable',valid)==valid,'availability changed')
            d[k]=choice
    return polls,previous


def table(rows):
    buf=io.StringIO(newline='')
    writer=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def checks(name,compiled):
    p=locked()
    base=WORK/name
    corpus=base/'corpus'
    tables=base/'tables'
    cache=base/'predictions'
    cert=corpus/'audit'/(name+'.json')
    audit=read(cert)
    plan=read(cache/'run.json')
    bridge=read(REG/'bridge/evidence/summary.json')
    original=ROOT/'build/regional/bridge'/bridge['name']/'corpus/digests.csv'
    prior={r['rgb_sha256'] for r in records(REG/'vision/evidence/frames.csv')}
    others={r['sha256'] for r in records(original)}
    pics=records(corpus/'digests.csv')
    ensure(digest(PLAN)==audit['layout'] and digest(corpus/'digests.csv')==audit['inventory']
       and len(pics)==p['images']==3072,'image count')
    overlap=sum(r['sha256'] in prior for r in pics)
    overlap2=sum(r['sha256'] in others for r in pics)
    ensure(overlap==audit['identical_to_prior'],'image overlap drift')
    known=[row.split(',')[0] for row in p['batch'][1:]]
    ensure(known==audit['sealed']==[a['key'] for a in plan['captures']],'different cameras')
    ensure(plan['device']=='cpu' and plan['threads']==4 and plan['model']==p['weights'],'optical version')
    for spec in plan['captures']:
        key=spec['key']
        note=read(corpus/'score'/key/'summary.json')
        ensure(spec['sha_rgb']==note['sha_rgb'] and spec['frames']==note['frames']==512
           and spec['output']==digest(cache/(key+'.npz'))
           and spec['sha_mount']==digest(corpus/'camera'/key/'mount.csv'),'broken input')
        ensure([int(a['frame']) for a in pics if a['clip']==key]==list(range(512)),'image inventory')
    signals=defaultdict(list)
    for d in records(base/'packet.csv'):signals[d['clip']].append(d)
    ensure(set(signals)==set(known),'wrong measurements')
    logs=[]
    sites={}
    consensus=Counter()
    both={k:([],[],[]) for k in ('high','low')}
    issue={k:[] for k in both}
    for pair in p['pairs']:
        alias=pair['id']
        lens.confirm_pair(corpus,pair,audit['snapshot'][alias])
        matched={}
        site=sites[alias]={'segment':pair['segment']}
        for level in ('high','low'):
            key=pair[level]
            real=lens.indexed(tables,key,'events.csv')
            pred=lens.indexed(tables,key,'predictions.csv')
            windows=[r for r in records(tables/'windows.csv') if r['clip']==key]
            values=lens.statistics(real,pred,windows)
            meta=lens.check_view(corpus,key,real,pred,windows)
            ensure(abs(meta['height']-pair['height' if level=='high' else 'lower'])<1e-4 and
                   abs(meta['pitch']-pair['pitch' if level=='high' else 'tilt'])<1e-4,'wrong mount')
            calls,edits=replay(base,key,signals[key],compiled)
            logs.extend(calls)
            issue[level].extend(calls)
            matched[level]=(real,calls,windows)
            site[level]=dict(clip=key,meta=meta,metrics=values,observations_changed=edits,decisions=compare(calls),
                             usable=sum(row['usable'] for row in calls))
            for dst,src in zip(both[level],(real,pred,windows),strict=True):dst.extend(src)
        site['pairs']=lens.paired(matched['high'][0],matched['low'][0])
        consensus.update(site['pairs'])
        for j,fields in ((1,('ref','stamp','frame','t','usable')),(2,('end','sign','true','target'))):
            for a,b in zip(matched['high'][j],matched['low'][j],strict=True):
                ensure(all(a[k]==b[k] for k in fields),'different reference')
    combined={k:dict(metrics=lens.statistics(*both[k],check=False),decisions=compare(issue[k]),
                     usable=sum(r['usable'] for r in issue[k])) for k in both}
    ensure(combined['low']['metrics']['matched']-combined['high']['metrics']['matched']==consensus['net'],
           'lost or duplicate vehicle')
    files=[PLAN,base/'packet.csv',cache/'run.json',cert,original,corpus/'digests.csv']
    files+=[tables/(k+'.csv') for k in ('events','predictions','windows')]
    return dict(name=name,files={f.relative_to(ROOT).as_posix():digest(f) for f in files},
          images=len(pics),prior_images=overlap,prior_bridge=overlap2,sites=sites,pooled=combined,
          paired=dict(consensus),compiled_votes=3*len(logs)),table(logs)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source')
    p.add_argument('--compiled',action='store_true')
    p.add_argument('--write',action='store_true')
    a=p.parse_args()
    ensure(not a.write or a.source and a.compiled,'first require C# comparison')
    proof=OUTPUT/'summary.json'
    data=OUTPUT/'polls.csv'
    name=a.source or read(proof)['name']
    value,ledger=checks(name,ROOT/'build/regional/sight/Trace.exe' if a.compiled else None)
    if a.write:put(data,ledger)
    if not a.source or a.write:
        ensure(data.read_bytes()==ledger.encode('ascii'),'poll ledger')
        value['polls']=digest(data)
        if a.write:put(proof,encode(value))
        ensure(read(proof)==value,'result drift')
    print('Images',value['images'],'prior overlaps',value['prior_images'],value['prior_bridge'])
    print('Pairs',value['paired'])
    for k,r in value['pooled'].items():print(k,r)
