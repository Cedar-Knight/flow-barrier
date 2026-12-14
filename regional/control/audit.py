"""Verify every requested trip, input pairing, lane transfer and replayable local decision."""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path
import struct
import tempfile

import numpy as np

from corridor import HERE
from messages import Local
from records import check,rows,digest,to_json
from scenarios import END,DEV,HOLD,NAMES,build
from check import CITIES

POLICIES=('fixed','clock','local','topo1','topo2','topo3','topo4','topo6',
          'rand1','rand2','rand3','rand4','rand6','road1','road2','road3',
          'draw1','draw2','draw3','roadAll','all','dense')
TRIPS=np.dtype([('entry','<i2'),('J','<i2'),('exit','<i2'),('free','<i2'),('borrowed','u1')])


def selected(layout,case,policy):
    topology=layout['order']
    order=[int(x) for x in case['site_order'].split()] if policy.startswith(('draw','rand')) else topology
    if policy.startswith(('draw','road')):order=[k for k in order if k>=3]
    if policy in ('fixed','clock'):return []
    if policy=='local':return [0,1]
    if policy in ('dense','all','roadAll'):return order
    return order[:int(policy[4:])]


def gates(r,events):
    state=[2,2]
    last=[-1000,-1000]
    stages=[None,None]
    at=[None,None]
    prior=[None,None]
    opened=aborted=closed=drain=0
    before=[-1,-1]
    for a in events:
        zone,t,want,old,cars=(int(a[k]) for k in ('zone','t','target','before','occupied'))
        phase=a['phase']
        check(zone in (0,1) and state[zone]==old and 1<=want<=3 and abs(old-want)==1,'Illegal change')
        check(t>before[zone] and cars>=0,'Gate clock or occupation')
        before[zone]=t
        step=stages[zone]
        if phase=='close':
            check(step is None and t-last[zone]>=(45 if old==2 else 30),'Overlapping closure')
            stages[zone]=('close',want,cars)
            at[zone]=t
        else:
            check(step is not None and step[1]==want and cars<=step[2],'Unexpected gate event')
            if phase=='abort':
                check(step[0]=='close' and (want!=2 or t-at[zone]==150) and t-at[zone]<=150,'Invalid abort')
                aborted+=1
            elif phase=='move':
                check(step[0]=='close' and cars==0 and 1<=t-at[zone]<150,'Move before clear')
                drain=max(drain,t-at[zone])
                stages[zone]=('move',want,0)
            elif phase=='check':
                check(step[0]=='move' and cars==0 and t-prior[zone]==int(r['transfer']),'Incomplete motion')
                stages[zone]=('check',want,0)
            elif phase=='open':
                check(step[0]=='check' and cars==0 and t-prior[zone]>=2,'Open before confirmation')
                opened+=1
                state[zone]=want
            else:raise ValueError('Unknown gate state')
            if phase in ('abort','open'):
                last[zone]=t
                stages[zone]=None
                closed+=t-at[zone]+1
        if r['policy'] not in ('clock','local'):
            check((state[0]-2)*(state[1]-2)>=0,'Inconsistent directional awards')
        prior[zone]=t
    check(state==[2,2] and stages==[None,None],'Incomplete restoration')
    check([opened,aborted,closed,closed,drain]==[int(r[k]) for k in
          ('changes','aborts','closing','checks','max_drain')],'Gate totals')
    if r['policy']=='fixed':check(len(events)==0 and int(r['borrowed'])==0,'Treated control')


def trips(r,case,ledger,demand,nominal):
    raw=gzip.decompress(ledger.read_bytes())
    size=len(demand)
    check(len(raw)==8+size*9 and raw[:4]==b'TID2' and struct.unpack_from('<i',raw,4)[0]==size,'Trip header')
    record=np.frombuffer(raw,dtype=TRIPS,offset=8)
    start=demand[:,0];pattern=demand[:,1];category=np.minimum(3,pattern)
    x=record['entry'];y=record['exit'];j=record['J'];free=record['free'];loan=record['borrowed']
    required=(category==0)|(category==2)
    peak=int(case['end'])
    check(np.array_equal(free,nominal[pattern]),'Route time mismatch')
    check(((x>=start)&(y>=x+free)&(y<=4800)&(loan<=1)).all(),'Impossible trip')
    check(np.all(np.where(category<3,(j>=x)&(j<y),j==-1)),'Junction chronology')
    check(int(r['end_s'])>=max(int(y.max()),END),'Outstanding trip')
    check(int(r['remaining'])==(y>=END).sum(),'End queue')
    check(int(r['both_full'])<=int(r['receiver_full']) and int(r['blocked_at_j'])<=int(r['rejected_moves_j']),'Spill count')
    check((int(r['blocked_at_j'])==0)==(int(r['first_block_j'])<0),'Spill timestamp')
    check(int(r['r_both'])<=int(r['r_full']) and int(r['r_blocked'])<=int(r['r_rejected']),'Reverse spill')
    check((int(r['r_blocked'])==0)==(int(r['r_first_block'])<0),'Reverse spill timestamp')
    times=y-start
    values={'trips':size,'completed':size,'waiting':(x-start).sum(),'driving':(y-x).sum(),
            'nominal':free.sum(),'at_peak':(y<peak).sum(),'j_peak':(required&(j<peak)).sum(),
            'b_peak':(required&(y<peak)).sum(),'at_end':(y<END).sum(),'j_end':(required&(j<END)).sum(),
            'b_end':(required&(y<END)).sum(),'borrowed':loan.sum(),
            'r_j_peak':((category==1)&(j<peak)).sum(),'r_j_end':((category==1)&(j<END)).sum()}
    check(values['j_peak']>=values['b_peak'] and values['j_end']>=values['b_end'],'Receiver count')
    for i,prefix in enumerate('ARCH'):
        sel=category==i
        n=int(sel.sum())
        check(n>0,'Empty stream')
        rank=(95*n-1)//100
        for k,v in dict(n=n,total=times[sel].sum(),wait=(x[sel]-start[sel]).sum(),
                        p95=np.partition(times[sel],rank)[rank],peak=(y[sel]<peak).sum(),end=(y[sel]<END).sum(),
                        borrowed=loan[sel].sum()).items():
            values[prefix+'_'+k]=v
    for k,v in values.items():check(int(r[k])==v,'Trip mismatch '+k)
    check(digest(ledger)==r['trip_sha'],'Trip SHA-256')


def replay(folder,r,case,layout,server,cells):
    prefix=folder/(r['case']+'.'+r['policy']+'.')
    measured=Path(str(prefix)+'observations.csv')
    decisions=Path(str(prefix)+'decisions.csv')
    if not decisions.exists():
        check(not measured.exists(),'Partial incident trace')
        return 0
    keep=selected(layout,case,r['policy'])
    fields=defaultdict(list)
    for item in rows(measured):
        check(set(item)=={'t','site','direction','enter','leave','speed_ratio','occupancy','stopped'},'Unexpected message field')
        t,k,d=(int(item[v]) for v in ('t','site','direction'))
        check(k in keep and 0<t<=END and t%15==0,'Unselected sensor')
        fields[t].append([k,d,*[item[v] for v in ('enter','leave','speed_ratio','occupancy','stopped')],1])
    records=list(rows(decisions))
    check([int(q['t']) for q in records]==list(range(15,END+1,15)),'Decision cadence')
    if r['policy'] in ('fixed','local','clock'):return 0
    server.reset(layout['join'],15,[cells[k]['storage_each'] for k in layout['path']],
                 [cells[k]['travel_s'] for k in layout['path']])
    miss=next(k for k in map(int,case['site_order'].split()) if k>=3)
    onset=int(case['onset'])
    for q in records:
        t=int(q['t'])
        is_lost=r['policy']!='dense' and onset<t<=onset+15*int(case['sensor_drop'])
        expected={(k,d) for k in keep if not (k==miss and is_lost)
                  for d in ([0,1] if k>=3 else [int(k==1)])}
        check({(v[0],v[1]) for v in fields[t]}==expected and len(fields[t])==len(expected),'Missing site measurement')
        a=server.observe(int(q['west']),int(q['east']),fields[t])
        check((a.west,a.east)==(int(q['vote_w']),int(q['vote_e'])),'Anonymous replay disagrees')
        check(abs(a.w_forward-float(q['w_in_pressure']))<.000011 and
              abs(a.e_reverse-float(q['e_out_pressure']))<.000011,'Pressure replay')
        check((a.w_alert or a.e_alert)==int(q['alarm']),'Response mismatch')
    return len(records)


def run_one(job):
    city,inputs,scheduled,result,rules,expected,transfer=job
    p=inputs/city;root=scheduled/city;folder=result/city
    layout=json.loads((p/'layout.json').read_text(encoding='utf8'))
    for file,h in layout['files'].items():check(digest(p/file)==h,'Map table mismatch')
    cells={int(r['id']):r for r in rows(p/'cells.csv')}
    nominal=np.array([sum(int(cells[int(q)]['travel_s']) for q in r['cells'].split()) for r in rows(p/'routes.csv')])
    cases={a['case']:a for a in rows(root/'cases.csv')}
    check(sorted(cases)==sorted(expected),'Wrong case manifest')
    check((folder/'complete.txt').read_text().splitlines()==
          [digest(root/'cases.csv'),digest(folder/'runs.csv'),digest(folder/'changes.csv')],'Damaged or incomplete run')
    events=defaultdict(list)
    for e in rows(folder/'changes.csv'):
        check(e['map']==city and e['policy'] in rules and e['case'] in cases,'Unknown intervention')
        events[e['case'],e['policy']].append(e)
    loads={}
    for k,c in cases.items():
        f=root/(k+'.txt')
        check(digest(f)==c['demand_sha'] and c['route_sha']==layout['files']['routes.csv'],'Requests or paths altered')
        data=np.loadtxt(f,delimiter=',',dtype=np.int32)
        check(len(data)==int(c['count']) and data.min()>=0 and data[:,1].max()<len(nominal),'Trip bounds')
        check((np.diff(data[:,0])>=0).all() and int(data[-1,0])<END,'Unordered departures')
        loads[k]=data
    ledger=set();n=replayed=switches=aborts=0
    with Local() as server:
        for r in rows(folder/'runs.csv'):
            key=(r['case'],r['policy'])
            case=cases[key[0]]
            check(r['map']==city and key not in ledger and key[1] in rules,'Mismatched arm')
            check(r['demand_sha']==case['demand_sha'] and r['route_sha']==case['route_sha'],'Unpaired')
            check(int(r['transfer'])==transfer and len(selected(layout,case,key[1]))==int(r['sites']),'Different actuator or site count')
            check(int(r['votes'])==150 and 0<=int(r['matched'])<=int(r['positive'])<=150,'Decision denominator')
            if key[1]=='dense':check(int(r['same'])==150,'Incomplete reference')
            check(int(r['samples'])==304,'Estimation window')
            try:
                trips(r,case,folder/('.'.join(key)+'.bin.gz'),loads[key[0]],nominal)
                gates(r,events[key])
                replayed+=replay(folder,r,case,layout,server,cells)
            except Exception as ex:raise RuntimeError(f'{city} {key} {ex}') from ex
            ledger.add(key)
            n+=int(r['trips']);switches+=int(r['changes']);aborts+=int(r['aborts'])
    check(ledger=={(k,p) for k in cases for p in rules},'Unbalanced experiment')
    check(len(list(folder.glob('*.bin.gz')))==len(ledger),'Unlisted trip file')
    check(replayed>0,'No isolated decision replay')
    print(city,'verified',len(ledger),'arms',n,'trips',switches,'changes',replayed,'anonymous votes',flush=True)
    return dict(map=city,cases=len(cases),runs=len(ledger),trips=n,switched=switches,aborted=aborts,replayed=replayed,
                results=digest(folder/'runs.csv'),gates=digest(folder/'changes.csv'),cases_sha=digest(root/'cases.csv'))


def check_all(result,scheduled,dev=False,workers=3,transfer=12,rules=POLICIES):
    targets=('fix',) if dev else CITIES
    seeds=DEV if dev else HOLD
    expected=[k+'-'+str(s) for k in NAMES for s in seeds]
    inputs=HERE/'inputs'
    with tempfile.TemporaryDirectory() as tmp:
        copy=Path(tmp)/'cases'
        build(inputs,copy,targets,seeds)
        for city in targets:
            check(digest(copy/city/'cases.csv')==digest(scheduled/city/'cases.csv'),'Different generated cases')
    jobs=[(city,inputs,scheduled,result,rules,expected,transfer) for city in targets]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(run_one,jobs))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('result',type=Path)
    ap.add_argument('scheduled',type=Path)
    ap.add_argument('--dev',action='store_true')
    ap.add_argument('--workers',type=int,default=3)
    ap.add_argument('--transfer',type=int,default=12)
    ap.add_argument('--out',type=Path)
    a=ap.parse_args()
    summaries=check_all(a.result,a.scheduled,a.dev,a.workers,a.transfer)
    if a.out:to_json(a.out,summaries)
