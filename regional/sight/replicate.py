"""Recalculate the native experiment from CSV files. Python 3.10+, standard library.

From the project root, or the extracted evidence directory, run
    python -BS regional/sight/replicate.py
This script has no game, inference, or analysis-code dependency.
"""
from __future__ import annotations
import argparse
import csv
from collections import Counter,defaultdict
from hashlib import sha256
from itertools import accumulate,product
import json
from math import ceil,isclose
from pathlib import Path
from statistics import median

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
DATA=ROOT/'build/regional/sight'
ARMS=('fixed','tidal')
PROFILES=('Morning','Evening','Balanced')
METHODS=('centre','random','ends','array','loops')
FIELDS=('id','request','direction','model')
CHANGES=('old','new','closed','empty','inverted','opened')


def ensure(value,text):
    if not value:raise ValueError(text)


def fingerprint(p):
    with p.open('rb') as f:
        h=sha256()
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))


def rows(p):
    with p.open('r',encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def close(a,b,tag):
    ensure(isclose(float(a),float(b),abs_tol=1e-9,rel_tol=1e-9),f'{tag}  {a} != {b}')


def ints(r,keys):return tuple(int(r[k]) for k in keys.split())


def trips(roster):
    queue=Counter()
    travel=0;wait=0;uses=0
    streams=([],[])
    for i,r in enumerate(roster):
        key,a,b,c,d,e,ch,way,g=ints(r,'id request admit spawn finish retire channel direction dx_cm')
        ensure(i==key and 0<=a<=b<c<d<e,'journey timing')
        ensure(g*(1-2*way)>=16500 and 0<=ch<6 and way==int(ch>=3),'signed travel')
        queue[a]+=1;queue[b]-=1
        uses+=int(ch in (2,5))
        travel+=d-c;wait+=c-a
        streams[way].append(d-a)
    queues=list(accumulate(q for t,q in sorted(queue.items())))
    ensure(min(queues)>=0 and queues[-1]==0,'unfinished queue')
    n=len(roster)
    out=dict(total_frames=travel+wait,entry_frames=wait,road_frames=travel,trips=n,
             borrowed=uses,peak_waiting=max(queues))
    for j,key in enumerate(('in','out')):
        out[key+'_frames']=sum(streams[j]);out[key+'_trips']=len(streams[j])
    return out,streams


def audit_lane(folder,records):
    strips=defaultdict(list)
    segments=defaultdict(set)
    for r in records:
        ch=int(r['channel']);s=ch if ch<=2 else 6-ch
        strips[s].append(ints(r,'admit retire channel'))
        segments[s].add(int(r['segment']))
    ensure(set(segments)==set(range(4)) and len(set.union(*segments.values()))==4
        and all(len(v)==1 for v in segments.values()),'lane identity')
    changes=rows(folder/'changes.csv')
    switches=[tuple(int(r[k]) for k in CHANGES) for r in changes]
    log=rows(folder/'decisions.csv')
    expected=[ints(v,'frame target') for v in log if v['moving']=='0' and v['width']!=v['target']]
    ensure(expected==[(q[2],q[1]) for q in switches],'missing fresh vote')
    checks=defaultdict(dict);motion=defaultdict(dict)
    for r in rows(folder/'interlock.csv'):
        k,t=ints(r,'closed t')
        ensure(t not in checks[k],'duplicated scan')
        checks[k][t]=r
    for r in rows(folder/'motion.csv'):
        k,t=ints(r,'closed t')
        ensure(t not in motion[k],'duplicated actuation')
        motion[k][t]=r
    ensure(set(motion)==set(checks)=={c[2] for c in switches},'unexplained actuation')
    width=2;latest=-1;lost=0
    stems={}
    for (a,b,c,d,e,f),row in zip(switches,changes,strict=True):
        ensure(c>latest and c%128==0 and e-d==416 and f-e==128 and a==width and abs(b-a)==1
               and 1<=b<=3 and c<d,'phase sequence')
        old,new=ints(row,'old_channel new_channel')
        segs=ints(row,'seg1 seg2 seg3')
        lane=min(a,b)
        ensure(old+new==6 and (new if b>a else old)==lane and {segs[1]}==segments[lane]
               and stems.setdefault(lane,segs)==segs and len(set(segs))==3,'road replaced')
        ensure(list(checks[c])==list(range(c,f+1)) and list(motion[c])==list(range(d,e+1)),'missing sample')
        for u,v,ch in strips[lane]:
            ensure(not(c<=u<f) and (v<d or u>=f),'entry or occupancy inside a transfer')
        ensure(sum(u<c and v>c for u,v,ch in strips[lane])==int(row['cars_on_closure']),'queue on closure')
        for j in range(d-1,f+1):
            q=checks[c][j]
            ensure(ints(q,'physical registered')==(0,0) and (j<d or q['confirmed']=='1'),'clearance readback')
        ensure(checks[c][e]['stage']=='invert' and checks[c][f]['stage']=='open','inversion time')
        for t,r in motion[c].items():
            ensure(ints(r,'step old new')==(t-d,a,b) and abs(float(r['max_error']))<1e-4,'joint geometry')
        close(motion[c][d]['center_z'],(a-2)*5,'initial centre')
        close(motion[c][e]['center_z'],(b-2)*5,'final centre')
        latest=f;width=b;lost+=f-c
    ensure(width==2,'loan still active')
    return switches,lost


def check_pair(folder,profile):
    a=rows(folder/'trips.csv')
    ledgers={arm:sorted((r for r in a if r['policy']==arm),key=lambda q:int(q['id'])) for arm in ARMS}
    n=148 if profile=='Balanced' else 200
    ensure(len(a)==2*n and all(len(v)==n for v in ledgers.values()),'unexpected traffic volume')
    tape=[]
    for l,r in zip(*ledgers.values(),strict=True):
        ensure(all(l[k]==r[k] for k in FIELDS),'requests differ')
        tape.append((*ints(l,'id request direction'),l['model']))
    truth=rows(folder/'result.csv')
    ensure([v['policy'] for v in truth]==list(ARMS),'arm split')
    total={};donor=[]
    for ref,arm in zip(truth,ARMS,strict=True):
        result,ways=trips(ledgers[arm])
        ensure(ref['profile']==profile and all(v==int(ref[k]) for k,v in result.items()),'game totals')
        if profile!='Balanced':donor.append(sorted(ways[int(profile=='Morning')]))
        total[arm]=result
    fixed,active=total.values()
    ensure(not fixed['borrowed'],'loan on fixed road')
    switches,lost=audit_lane(folder,ledgers['tidal'])
    ensure(len(switches)==int(truth[1]['swaps']),'unlogged loan')
    item=dict(n=n,before=fixed['total_frames'],after=active['total_frames'],
         entry=fixed['entry_frames']-active['entry_frames'],road=fixed['road_frames']-active['road_frames'],
         q0=fixed['peak_waiting'],q1=active['peak_waiting'],uses=active['borrowed'],lost=lost,
         switches=len(switches),tape=sha256(json.dumps(tape,separators=(',',':')).encode()).hexdigest())
    if donor:
        left,right=donor
        ensure(len(left)==len(right)==45,'opposing volume')
        j=ceil(.95*len(left))-1
        item.update(p95=right[j]/left[j],donor0=sum(left),donor1=sum(right))
    return item


def recalculate(experiment):
    data=[];matched={}
    for job in experiment['jobs']:
        home=DATA/job['name']
        is_counter=job['design']=='counters'
        ensure((home/'optical.csv').is_file()!=is_counter and
               (home/'physical-counters.txt').is_file()==is_counter,'wrong build')
        ensure([int(z) for z in (home/'rig.txt').read_text().splitlines()]==[job['slot'],job['rig']],'camera placement')
        ensure((home/'seed.txt').read_text().strip()==str(job['seed']),'request seed')
        for i,case in enumerate(job['cases'],1):
            p=case['profile'];h=home/f'run-{i:02d}-{p}'
            cfg,=rows(h/'setup.csv')
            ensure(cfg['policy']==('Counter' if is_counter else 'Vision')+str(case['size']),'sensor count')
            item=check_pair(h,p)
            ensure(item['tape']==matched.setdefault((job['index'],p),item['tape']),'different requests across methods')
            data.append(dict(session=home.name,i=i,seed=job['index'],p=p,m=case['method'],**item))
    ensure(len(set(matched.values()))==15 and len(data)==75,'incomplete experiment')
    return data


def quantile(values,p):
    pos=(len(values)-1)*p;lo=int(pos);hi=ceil(pos)
    return values[lo]+(pos-lo)*(values[hi]-values[lo])


def band(values,expected):
    ordered=sorted(values)
    for q,value in zip((.025,.975),expected,strict=True):
        close(quantile(ordered,q),value,'paired range')


def recompute(results,data):
    for group,cases in [('Peaks',PROFILES[:2]),('All',PROFILES)]+[(p,[p]) for p in PROFILES]:
        table=results[group]['methods']
        boot={}
        for m in METHODS:
            ref=table[m]
            batch=[v for v in data if v['m']==m and v['p'] in cases]
            ensure(len(batch)==len(cases)*5,'wrong number of runs')
            def total(k):return sum(v[k] for v in batch)
            n=total('n')
            gain=1-total('after')/total('before')
            for k,value in dict(n=n,pairs=len(batch),completed=2*n,saving=gain,fixed=total('before')/n,
                       active=total('after')/n,swaps=total('switches'),borrowed=total('uses'),
                       entry_change=total('entry')/n,travel_change=total('road')/n,
                       peak_before=total('q0')/len(batch),peak_after=total('q1')/len(batch),
                       closure_cost=total('lost')).items():close(value,ref[k],m+' '+group+' '+k)
            opp=[v for v in batch if v.get('p95')]
            if opp:
                prop=sum(v['donor1'] for v in opp)/sum(v['donor0'] for v in opp)
                close(prop,ref['opposite_mean_ratio'],'opposing mean')
                vals=[v['p95'] for v in opp]
                close(max(vals),ref['opposite_p95_max'],'worst P95')
                close(median(vals),ref['opposite_p95_median'],'median P95')
                close(sum(q>1.1 for q in vals),ref['p95_cost'],'P95 count')
            pairs=[(sum(v['before'] for v in batch if v['seed']==k),sum(v['after'] for v in batch if v['seed']==k))
                   for k in range(1,6)]
            dist=[1-sum(x[1] for x in draw)/sum(x[0] for x in draw) for draw in product(pairs,repeat=5)]
            band(dist,ref['band']);boot[m]=dist
            if group=='Peaks':print(m,n,'per arm',f'{gain:.3%}',ref['swaps'],'switches')
        contrast=results[group]['comparison']
        close(table['centre']['saving']-table['random']['saving'],contrast['centre_less_random'],'location gap')
        band([a-b for a,b in zip(boot['centre'],boot['random'])],contrast['difference_band'])
        if group not in ('Balanced','All') and min(boot['loops'])>0:
            for m in METHODS[:-1]:
                close(table[m]['saving']/table['loops']['saving'],table[m]['retention'],'benefit ratio')
                band([a/b for a,b in zip(boot[m],boot['loops'])],table[m]['retention_band'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--session',help='Inspect complete cases of one separate pilot')
    option=p.parse_args()
    if option.session:
        for f in sorted((DATA/option.session).glob('run-*')):
            if (f/'result.csv').is_file():
                r=check_pair(f,f.name.split('-')[-1])
                print(f.name,r['n'],r['before'],r['after'],r['uses'],r['switches'])
        return
    lock=HERE/'matrix.json'
    r=read(HERE/'evidence/results.json')
    ensure(r['matrix']==fingerprint(lock),'matrix changed')
    data=recalculate(read(lock))
    recompute(r['methods'],data)
    print('Verified',sum(v['n']*2 for v in data),'journeys and',sum(v['switches'] for v in data),
          'lane changes in',len(data),'paired rounds. Five request seeds.')


if __name__=='__main__':main()
