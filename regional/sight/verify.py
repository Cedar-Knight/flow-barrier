"""Independent checks for native Tidal Sight pairs. No inference or target data in the policy."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean,median

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from demo.verify import (END,HOLD,POLICIES,schedule,check,physical,allocation,journey_totals,convert)
from regional.show.verify import FLOATS,verify_motion,verify_samples

WORK=ROOT/'build/regional/sight'
TRANSIT=416
WINDOW=128
KEYS='trips changes decisions samples result setup envelope interlock motion votes reference'.split()
SENSOR='span valid gap pairs_f in_f out_f stock_f stopped_f speed_f quality_f pairs_b in_b out_b stock_b stopped_b speed_b quality_b model_ms'.split()
VOTES='valid vote streak f b room_f room_b conf'.split()
WORDS={'stage','source','mechanism','e_at','w_at','m1_at','m2_at','m3_at'}
REALS=set(FLOATS)|{'x','z'}|{side+'_'+v for side in ('w','e') for v in VOTES[3:]}


def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)


def read(path):
    return {q:[{k:(v if k in WORDS else float(v) if k in REALS else int(v) if k=='policy' and q=='decisions' else convert(k,v))
                for k,v in row.items()} for row in rows(path/(q+'.csv'))] for q in KEYS}


def sha(path):
    with path.open('rb') as f:
        d=hashlib.sha256()
        for b in iter(lambda:f.read(1048576),b''):d.update(b)
    return d.hexdigest()


def pct(values,q=.95):
    # Empirical nearest rank. Explicitly keep all opposing trips.
    return sorted(values)[max(0,math.ceil(len(values)*q)-1)]


def check_packet(r):
    w=[float(r[k]) for k in SENSOR]
    check(all(math.isfinite(z) for z in w),'tap value')
    check(0<=w[1]<=w[0]+.001 and 0<=w[0]<=128.001 and w[2]>=0,'window')
    for i in (3,10):
        check(all(0<=n<=128 and n.is_integer() for n in w[i:i+3]),'integer counts')
        check(0<=w[i+3]<=64 and all(0<=n<=1.00001 for n in w[i+4:i+7]),'occupancy fractions')
    check(0<=int(r['boxes'])<=20 and float(r['wall_ms'])>0 and
          (0<=w[-1]<=float(r['wall_ms'])+1 or (w[-1]==-1 and r['boxes']=='0')),'inference time or boxes')
    check(float(r['t'])>=0 and abs(float(r['offset']))<=5.00001,'camera pose')


def exposures(session):
    records=defaultdict(dict)
    previous={}
    for r in rows(session/'optical.csv'):
        key=int(r['round']),int(r['site'])
        check(key[0]>=1 and key[1] in range(5),'camera key')
        check_packet(r)
        m=records[key]
        check(int(r['frame'])==len(m) and r['t'] not in m,'frame sequence')
        if m:check(float(r['t'])>previous[key],'timestamp order')
        previous[key]=float(r['t'])
        m[r['t']]=r
    check(bool(records),'missing optics')
    return records


def replay(n,lines,exe):
    result=subprocess.run([str(exe),str(n)],input=''.join(x+'\n' for x in lines),
                          text=True,capture_output=True,timeout=40,check=True)
    data=[[float(v) for v in r.split(',')] for r in result.stdout.splitlines()]
    check(len(data)==len(lines) and all(len(r)==20 for r in data),'policy replay size')
    return data


def drive(a,cams,end,exe,blackout):
    assignment=a['changes']
    expected=list(range(0,end+1,WINDOW))
    check([v['t'] for v in a['votes']]==[d['frame'] for d in a['decisions']]==expected,'decision cadence')
    records=[];signals=[];predicted=[];ages=[];clean=[];rejected=[]
    for t,v,z in zip(expected,a['votes'],a['decisions']):
        active=next((c for c in assignment if c['closed']<t<=c['opened']),None)
        width=allocation(assignment,t-1)
        pending=0 if not active else active['new']-active['old']
        restore=int(t>=END)
        source='end' if restore else 'hold' if pending else 'sensor'
        check((width,int(pending!=0),source)==(z['width'],z['moving'],z['source']),f'actuator state at {t}')
        if not pending and z['target']!=width:predicted.append((t,z['target']))
        msg=[str(t),str(width),str(pending),str(restore)]
        filtered=msg.copy()
        if len(cams)<5:check(not any(v.get(k+'_at') for k in ('m1','m2','m3')),'unassigned site')
        for j,side in enumerate(('w','e','m1','m2','m3') if len(cams)==5 else ('w','e')):
            at=v[side+'_at']
            if at=='':
                msg.append('-')
                filtered.append('-')
                continue
            check(j<len(cams) and at in cams[j],f'unknown packet {at}')
            check(0<=float(at),'invalid clock')
            m=cams[j][at]
            fields=[at]+[m[k] for k in SENSOR]
            msg+=fields
            if float(at)>t:
                # In a serial pilot the renderer was ahead of the simulation
                # for one vote. CounterWindow.Valid must reject it. Check the
                # complete stateful sequence again with such packets removed.
                filtered.append('-')
                rejected.append(dict(frame=t,site=j,at=float(at)))
            else:
                ages.append(t-float(at))
                filtered+=fields
        signals.append(','.join(msg))
        clean.append(','.join(filtered))
        records.append([t,z['usable'],z['policy'],z['target']]+[v[side+'_'+k] for side in ('w','e') for k in VOTES])
    decoded=replay(len(cams),signals,exe)
    if rejected:check(replay(len(cams),clean,exe)==decoded,'decision depends on a future stamp')
    for row,log in zip(decoded,records):
        for k,(x,y) in enumerate(zip(row,log)):
            check(math.isclose(x,y,abs_tol=2e-6,rel_tol=2e-6),f'policy mismatch at {log[0]} field {k}: {x} vs {y}')
    check(predicted==[(c['closed'],c['new']) for c in assignment],'switch not authorized by image policy')
    if blackout:
        check(not assignment and all(v[1]==0 for v in decoded) and
              all(float(r['model_ms'])==-1 for site in cams for r in site.values()),'blackout allowed a change')
    return dict(steps=len(decoded),future_rejected=rejected,usable=sum(int(v[1]) for v in decoded),age_p50=median(ages),age_p95=pct(ages),
                input_digest=hashlib.sha256(('\n'.join(signals)+'\n').encode('ascii')).hexdigest())


def road(a,tidal,by_id,injected):
    changes=a['changes']
    state=2;prior=-1
    strips={}
    for i,c in enumerate(changes):
        closed,empty,inv,opened=(c[k] for k in ('closed','empty','inverted','opened'))
        to=c['new'];ch=min(state,to);before=ch if to<state else 6-ch
        check(c['old']==state and to in (1,2,3) and abs(to-state)==1 and closed>prior,'overlap or phase order')
        check((c['old_channel'],c['new_channel'])==(before,6-before),'physical route')
        check(closed<empty and empty+TRANSIT==inv==opened-HOLD,'transfer duration')
        group=tuple(c[k] for k in ('seg1','seg2','seg3'))
        check(len(set(group))==3 and min(group)>0 and strips.setdefault(ch,group)==group,'physical segments')
        members=[r for r in tidal if physical(r['channel'])==ch]
        check(all(r['segment']==group[1] for r in members),'changed road segment')
        used=[r for r in members if r['channel']==before and r['admit']<closed]
        latest=max([closed]+[v['retire'] for v in used])
        delay=97 if injected and i==0 else 0
        check(latest+1+delay==empty and c['cars_on_closure']==sum(r['retire']>closed for r in used),'drain')
        for r in members:
            check(not (closed<=r['admit']<opened) and not (r['admit']<opened and r['retire']>empty),
                  'occupied during switch')
        state=to;prior=opened
    check(state==2,'lane was not restored')
    verify_motion(a,tidal,TRANSIT,injected)
    seen=defaultdict(list)
    for p in a['reference']:
        r=by_id[p['trip']]
        check(p['d']==r['direction'] and r['spawn']<=p['t']<r['retire'],'position identity')
        check(abs(p['z']-5*(physical(r['channel'])-1.5))<=1.101 and abs(p['x'])<=79.001,'trajectory bounds')
        seq=seen[p['trip']]
        if seq:
            prior=seq[-1]
            diff=(p['x']-prior['x'])*(1-2*p['d'])
            check(prior['t']+1==p['t'] and -.101<=diff<=24.001,'motion samples')
        seq.append(p)
    check(set(seen)==set(by_id),'missing trajectories')
    for k,seq in seen.items():
        s=1-2*by_id[k]['direction']
        check(s*seq[0]['x']<-50 and s*seq[-1]['x']>50 and
              next(v['t'] for v in seq if s*v['x']>=0)==by_id[k]['center'],'missing signed crossing')
    return seen


def paired(a,source='Vision'):
    cfg,=a['setup']
    profile=cfg['profile']
    check(cfg['mechanism']=='Spine' and cfg['policy'] in {source+str(k) for k in (1,2,5)} and
          (cfg['transfer'],cfg['interval'],cfg['hold'])==(TRANSIT,WINDOW,HOLD),'setup')
    check([r['policy'] for r in a['result']]==list(POLICIES),'paired results')
    check([r['swaps'] for r in a['result']]==[0,len(a['changes'])],'count of switches')
    last=max(END,max(t['retire'] for t in a['trips']),max([0]+[c['opened'] for c in a['changes']]))
    check(last<=END+6144,'timeout')
    life=defaultdict(list)
    segments=defaultdict(set)
    for r in a['trips']:
        ch=r['channel'];way=r['policy']
        check(way in POLICIES and ch in range(6) and r['direction']==int(ch>=3),'wrong direction')
        check(0<=r['request']<=r['admit']<r['spawn']<=r['path_mid']<r['finish']<r['retire'] and
              r['spawn']<r['center']<r['finish'],'trip timeline')
        check(16500<=r['end_cm']<=18800 and r['dx_cm']==r['end_cm']*(1-2*r['direction']),'trip displacement')
        check(r['model'] and r['vehicle']>0 and r['segment']>0,'missing vehicle data')
        width=2 if way=='fixed' else allocation(a['changes'],r['admit'])
        check(ch in list(range(width))+list(range(3,7-width)),'admission with wrong direction')
        segments[way,physical(ch)].add(r['segment'])
        life[r['vehicle']].append((r['admit'],r['retire']))
    check(len(segments)==8 and all(len(v)==1 for v in segments.values()) and len(set.union(*segments.values()))==8,
          'wrong lane identity')
    for visits in life.values():
        visits.sort()
        check(all(l[1]<=r[0] for l,r in zip(visits,visits[1:])),'concurrent ID reuse')
    groups={};events={}
    for out in a['result']:
        way=out['policy']
        batch=sorted((r for r in a['trips'] if r['policy']==way),key=lambda v:v['id'])
        check(out['profile']==profile and [r['id'] for r in batch]==list(range(out['trips'])),'incomplete or mixed')
        schedule(profile,batch,len(batch))
        events[way]=journey_totals(batch,out,last)
        groups[way]=batch
    for left,right in zip(*groups.values(),strict=True):
        check(all(left[k]==right[k] for k in ('id','request','direction','model')),'unmatched request')
    verify_samples(a['samples'],events,groups['tidal'],a['changes'],last,TRANSIT)
    return groups,last


def stats(a,groups):
    fixed,active=a['result']
    n=fixed['trips']
    profile=fixed['profile']
    f=fixed['total_frames'];b=active['total_frames']
    out=dict(trips_per_arm=n,baseline=f/n,active=b/n,saving=1-b/f,base_frames=f,active_frames=b,
             peak_before=fixed['peak_waiting'],peak_after=active['peak_waiting'],completed=2*n,
             entry_before=fixed['entry_frames']/n,entry_after=active['entry_frames']/n,
             travel_before=fixed['road_frames']/n,travel_after=active['road_frames']/n,
             min_gap=min(fixed['min_gap'],active['min_gap']),min_side=a['envelope'][0]['minimum_side_margin'],
             swaps=len(a['changes']),borrowed=active['borrowed'],lost=sum(c['opened']-c['closed'] for c in a['changes']))
    out['loans']=[(r['old'],r['new'],r['closed'],r['empty'],r['inverted'],r['opened']) for r in a['changes']]
    identity=[(r['id'],r['request'],r['direction'],r['model']) for r in groups['tidal']]
    out['tape']=hashlib.sha256(json.dumps(identity,separators=(',',':')).encode()).hexdigest()
    for way,group in groups.items():
        for d,side in enumerate(('in','out')):
            total=[r['finish']-r['request'] for r in group if r['direction']==d]
            out[way+'_'+side]=dict(n=len(total),total=sum(total),mean=mean(total),p95=pct(total))
    if profile!='Balanced':
        opposite='out' if profile=='Morning' else 'in'
        out['opposite_p95_ratio']=out['tidal_'+opposite]['p95']/out['fixed_'+opposite]['p95']
        out['opposite_mean_ratio']=out['tidal_'+opposite]['mean']/out['fixed_'+opposite]['mean']
    return out


def diagnostics(cams):
    rr=[m for site in cams for m in site.values()]
    actual=[float(v['model_ms']) for v in rr if float(v['model_ms'])>=0]
    full=[float(v['wall_ms']) for v in rr]
    dt=[float(v['t'])-float(u['t']) for site in cams for u,v in zip(site.values(),list(site.values())[1:])]
    return dict(packets=len(rr),valid_rgb=len(actual),frame_p50=median(dt),frame_p95=pct(dt),frame_max=max(dt),
                infer_p50=median(actual) if actual else None,infer_p95=pct(actual) if actual else None,
                pipe_p50=median(full),pipe_p95=pct(full),offset_max=max(abs(float(v['offset'])) for v in rr))


def audit(session,exe):
    log=(session/'session.log').read_text(encoding='utf-8-sig')
    physical=(session/'physical-counters.txt').is_file()
    ready='Physical counters ready' if physical else 'RGB worker ready'
    check(all(k in log for k in ('Exit dedicated session',ready,'COMPLETE round=')) and
          not any(k in log for k in ('ERROR ','Optics fault','TEST TIMEOUT')),'unclean session')
    injected=(session/'fault.txt').is_file()
    dark=(session/'drop-camera.txt').is_file()
    interaction=(session/'exercise.txt').is_file()
    if physical:
        check(not (dark or interaction or injected or (session/'inference').exists() or
                   (session/'optical.csv').exists() or 'RGB worker' in log),'image input in counter reference')
    opt=None if physical else exposures(session)
    slot,count=(map(int,(session/'rig.txt').read_text(encoding='ascii').splitlines())
                if (session/'rig.txt').is_file() else (2,2))
    seed=int((session/'seed.txt').read_text(encoding='ascii')) if (session/'seed.txt').is_file() else 3917
    check(slot in range(5) and count in (2,5) and 1<=seed<=1000000,'camera layout')
    summaries=[];cancelled=[]
    ident=[]
    for num,p in enumerate(sorted(session.glob('run-*-*')),1):
        if not (p/'result.csv').is_file():
            check(interaction and f'CANCEL round={num} ' in log,'unexplained incomplete round')
            cancelled.append(num)
            continue
        a=read(p)
        cfg,=a['setup'];n=int(cfg['policy'][-1])
        profile=cfg['profile']
        check(p.name==f'run-{num:02d}-{profile}' and num==cfg['round'] and
              f'COMPLETE round={num} ' in log,'unlogged or unordered round')
        check(n==1 or n==count,'wrong active sensor rig')
        if physical:
            from counts import packets
            cams=packets(a,slot,n,SENSOR,WINDOW,check)
            for v in a['votes']:
                check(all(v[k]==('' if not v['t'] else str(v['t'])) for k in
                          ('w_at','e_at','m1_at','m2_at','m3_at')[:n]),'counter period mismatch')
        else:
            cams=[opt[num,j] for j in range(n)]
            check(all(cams) and {j for r,j in opt if r==num}==set(range(n)),'camera count')
        groups,last=paired(a,'Counter' if physical else 'Vision')
        drive_result=drive(a,cams,last,exe,dark)
        positions=road(a,groups['tidal'],{t['id']:t for t in groups['tidal']},injected)
        detail=stats(a,groups)
        if not physical:detail.update(diagnostics(cams))
        detail.update(drive_result)
        detail['measurement']='engine' if physical else 'camera'
        detail.update(session=session.name,number=num,profile=profile,sites=n,slot=slot if n==1 else None,seed=seed,
                      blackout=dark,interruption=injected,
                      rows=sum(map(len,positions.values())),last=last,files={k:sha(p/(k+'.csv')) for k in KEYS})
        summaries.append(detail);ident.append(profile+','+str(n))
        print(session.name,num,profile,n,'arms',detail['completed'],'changes',detail['swaps'],
              'gain %.3f%%'%(detail['saving']*100),'usable',detail['usable'],'/',detail['steps'],
              'engine' if physical else 'p95 %.2f ms'%detail['pipe_p95'],flush=True)
    check(bool(summaries) and cancelled==([1] if interaction else []),'round mismatch')
    if interaction:check('CHECK pause, panel' in log and 'CHECK replay in motion' in log,'manual controls')
    if (session/'lineup.txt').is_file():
        check(ident==(session/'lineup.txt').read_text(encoding='ascii').splitlines(),'missing sessions')
    return dict(optical=None if physical else sha(session/'optical.csv'),cancelled=cancelled,rounds=summaries)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('sessions',nargs='+',type=Path)
    p.add_argument('--trace',type=Path,default=WORK/'Trace.exe')
    p.add_argument('--save',type=Path)
    args=p.parse_args()
    output={s.name:audit(s,args.trace) for s in args.sessions}
    if args.save:
        with args.save.open('x',encoding='utf8',newline='\n') as f:
            json.dump(output,f,sort_keys=True,indent=2,allow_nan=False)
            f.write('\n')
