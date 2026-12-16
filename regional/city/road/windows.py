"""Aligned diagnostic windows in a real intervention and no-loan control.

All periods are (start, end] in simulation ticks. Measurements are made before
the action at each tick. Results include both withdrawals and the full horizon.
Engine lane assignments are not spatial occupancy or completed journeys.
"""
from collections import Counter,defaultdict
from datetime import datetime
import argparse
import math
from pathlib import Path
import json
import numpy as np
from prove import rows,rows_out,check,digest,safety,read_vehicles,RUNS,EVID,to_json
from phases import validate_phases
from conditions import pairing

def read_config(path):
    return (path/'street.txt').read_text().splitlines()

def calendar(action,baseline):
    a,b=(list(rows(p/'cost.csv')) for p in (action,baseline))
    check(len(a)>1 and len(a)==len(b),'Cost coverage')
    check(all(u[k]==v[k] for u,v in zip(a,b) for k in ('tick','game_frame','day_frame','night')),'Clock mismatch')
    dt=[abs((datetime.fromisoformat(u['game_time'])-datetime.fromisoformat(v['game_time'])).total_seconds()) for u,v in zip(a,b)]
    return dict(max_calendar_delta_sec=max(dt),weather={k:max(abs(float(u[k])-float(v[k])) for u,v in zip(a,b))
                for k in ('rain','fog','cloud')},checkpoints=len(a))

def match(action,control):
    check((control/'shadow.txt').is_file() and not (action/'shadow.txt').exists(),'No eligibility-only control')
    for name in ('lab.txt','street.txt','eligibility.txt','signals.txt','gap.txt','survey.txt','weather.txt','reverse.txt'):
        def cfg(p):return (p/name).read_text().strip() if (p/name).exists() else None
        check(cfg(action)==cfg(control),'Condition mismatch '+name)
    check((action/'lanes.csv').read_bytes()==(control/'lanes.csv').read_bytes(),'Initial lane difference')
    if (action/'signals.txt').is_file():
        for d in (action,control):check(validate_phases(d),'Missing phase proof')
        # The 'changed' bit is intentionally not compared. It measures whether
        # the existing signal already equalled the desired state at takeover.
        for x,y in zip(rows(action/'junctions.csv'),rows(control/'junctions.csv'),strict=True):
            check(all(x[k]==y[k] for k in x if k!='changed'),'Mismatched signal schedule')
    versions=[{r['name']:r['sha256'] for r in rows(p/'versions.csv')} for p in (action,control)]
    changed=sorted(k for k in set().union(*versions) if versions[0].get(k)!=versions[1].get(k))
    for item in ('Fix the Traffic.crp','Assembly-CSharp.dll','UnityEngine.dll','TMPE.API.dll'):
        check(item in versions[0] and item not in changed,'Engine or scenario changed')
    if (action/'signals.txt').is_file():
        check('Ends.cs' not in changed and 'TrafficManager.dll' not in changed,'Signal implementation changed')
    if (action/'weather.txt').exists():
        check('Weather.cs' not in changed and 'Weather.cs' in versions[0],'Weather implementation changed')
    return dict(versions_different=changed,**calendar(action,control),**pairing(action,control))

def periods(data):
    a,t,b,r,end=data['request'],data['opened'],data['opened']+data['hold'],data['restored'],data['frames']
    return [('before',0,a),('withdraw',a,t),('loan',t,b),('return',b,r),('restored',r,end),('all',0,end)]

def assignments(path,spans,active):
    chain,nodes,*rest=read_config(path)
    chain=list(map(int,chain.split()));nodes=list(map(int,nodes.split()))
    sign={s:(a,b) for s,a,b in zip(chain,nodes,nodes[1:])}
    near={int(r['segment']) for r in rows(path/'segments.csv') if
          int(r['a']) in (nodes[0],nodes[-1]) or int(r['b']) in (nodes[0],nodes[-1])}
    near-=set(chain)
    check(near,'No connected branches')
    def direction(suffix):
        where={}
        for r in rows(path/('lanes'+suffix+'.csv')):
            s=int(r['segment'])
            if s in sign:
                k=int(r['slot'])
                arc=(int(r['a']),int(r['b']))
                check(arc in (sign[s],sign[s][::-1]),'Segment orientation')
                where[s,k]=1 if arc==sign[s] else -1
        return where
    original=direction('')
    during=direction('-borrowed') if active else original
    selected={(int(r['segment']),int(r['slot'])) for r in rows(path/'strip.csv')}
    check(original.keys()==during.keys() and (not active or selected=={k for k in during if during[k]!=original[k]}),
          'Unexpected treatment')
    # A compact lookup classifies assigned segment slots in their own phase.
    segrole=np.zeros(65536,np.int8)
    segrole[chain]=1;segrole[list(near)]=2
    vehicles=read_vehicles(path)
    census={int(r['tick']):r for r in rows(path/'census.csv')}
    local=vehicles[segrole[vehicles['segment']]==1]
    adjacent=vehicles[segrole[vehicles['segment']]==2]
    labels=np.zeros(len(local),np.int8);chosen=np.zeros(len(local),bool)
    open_t,close_t=spans[2][1:]
    for key in original:
        flag=(local['segment']==key[0])&(local['slot']==key[1])
        labels[flag]=original[key]
        if key in selected:
            chosen|=flag
            labels[flag&(local['t']>open_t)&(local['t']<=close_t)]=during[key]
    if active:
        # The residual bookings have no simple direction during a withdrawal.
        for phase,l,r in (spans[1],spans[3]):
            labels[chosen&(local['t']>l)&(local['t']<=r)]=0
    return vehicles,census,local,adjacent,labels

def movement(path,spans,active):
    vehicles,census,local,adjacent,labels=assignments(path,spans,active)
    def row(phase,l,r,zone,count,stand,number):
        return dict(run=path.name,phase=phase,lo=l,hi=r,zone=zone,snapshots=(r-l)//8,vehicle_samples=count,
            near_stop_samples=stand,avg_active=round(8*count/(r-l),4),avg_near_stop=round(8*stand/(r-l),4),
            near_stop_pct=round(100*stand/count,5) if count else None,unique_observed=number)
    for phase,l,r in spans:
        check(l%8==r%8==0 and 0<=l<r,'Invalid window')
        group=[census[t] for t in range(l+8,r+1,8)]
        count,stop=(sum(int(v[k]) for v in group) for k in ('vehicles','stationary'))
        a,b=np.searchsorted(vehicles['t'],(l,r),side='right')
        check(b-a==count and np.count_nonzero(vehicles['v100'][a:b]<10)==stop,'Census mismatch')
        yield row(phase,l,r,'city',count,stop,None)
        incl=(local['t']>l)&(local['t']<=r)
        side=[('corridor',local[incl]),('priority',local[incl&(labels==1)]),
              ('opposite',local[incl&(labels==-1)]),('direction_unassigned',local[incl&(labels==0)]),
              ('neighbour_arms',adjacent[(adjacent['t']>l)&(adjacent['t']<=r)])]
        check(len(side[0][1])==sum(len(v[1]) for v in side[1:4]),'Direction partition')
        for key,selected_rows in side:
            yield row(phase,l,r,key,len(selected_rows),int(np.count_nonzero(selected_rows['v100']<10)),
                      len(np.unique(selected_rows['identity'])))

def analyse(action,control,out,*,evidence=EVID):
    details=match(action,control)
    control_clock=safety(action)
    proof=json.loads((evidence/'street'/action.name/'verification.json').read_text())
    check(control_clock['opened'] and control_clock['restored'] and json.loads(json.dumps(control_clock))==proof['guard'],
          'Incomplete or changed phase ledger')
    spans=periods(control_clock)
    ledger=[]
    for path,treatment in ((control,False),(action,True)):
        audited=evidence/'street'/path.name/'audit.json'
        info=json.loads(audited.read_text())
        check(info['mode']=='Street' and info['run']==path.name and info['end']==spans[-1][2],'Unverified run')
        for key in ('census.csv','cars.bin','street.txt','lanes.csv','segments.csv','cost.csv','versions.csv'):
            check(digest(path/key)==info['files'][key],'Source changed since validation')
        ledger+=list(movement(path,spans,treatment))
    summary=[]
    for b,a in zip(ledger[:len(ledger)//2],ledger[len(ledger)//2:],strict=True):
        check(a['phase']==b['phase'] and a['zone']==b['zone'],'Zone order')
        pct=a['near_stop_pct'];ref=b['near_stop_pct']
        summary.append(dict(phase=a['phase'],zone=a['zone'],control_pct=ref,trial_pct=pct,
            difference_pp=None if pct is None or ref is None else round(pct-ref,5),
            control_waiting=b['avg_near_stop'],trial_waiting=a['avg_near_stop'],
            difference_waiting=round(a['avg_near_stop']-b['avg_near_stop'],4)))
    rows_out(out/'samples.csv',ledger);rows_out(out/'differences.csv',summary)
    to_json(out/'conditions.json',dict(action=action.name,control=control.name,scope='descriptive',
       mechanism_verified=proof['mechanism_verified'],diagnostic_only=not proof['mechanism_verified'],
       times='measurement before transition, windows (lo, hi]',units='vehicle samples, pct or percentage points',
       assumptions='Each arm is one fresh simulation. Diverging traffic is not an estimate of a causal effect.',**details))
    for r in summary:
        if r['phase'] in ('before','loan','all') and r['zone'] in ('city','corridor','opposite'):
            print(*(r[k] for k in ('phase','zone','control_pct','trial_pct','difference_pp')))
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('trial');p.add_argument('control')
    a=p.parse_args()
    check(a.trial.isalnum() and a.control.isalnum(),'Run labels')
    analyse(RUNS/a.trial,RUNS/a.control,EVID/'street'/(a.trial+'-'+a.control))
