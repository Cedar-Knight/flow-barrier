"""Paired request-to-exit reports. All map outcomes use the same case manifest."""
from collections import defaultdict
from pathlib import Path
import argparse
import json
import shutil
import numpy as np

from audit import CITIES,POLICIES
from corridor import HERE
from records import rows,write_csv,check,digest

KEYS=('trips','waiting','driving','changes','aborts','borrowed','queue_s','peak_queue','branch_queue',
      'j_peak','b_peak','r_j_peak','R_peak','j_end','b_end','remaining','both_full','r_both','receiver_full',
      'r_full','blocked_at_j','r_blocked','votes','same','positive','matched','alert_windows','outside_alerts',
      'episode_alerts','first_alert','first_new_alert','closing','old_demand_moves','pair_windows','request_windows')


def time(r):
    return int(r['waiting'])+int(r['driving'])


def ratio(value,ref):
    return round(100*value/ref,5) if ref else ''


def changes(row,base,key):
    return int(row[key])-int(base[key])


def effect(city,r,base,dense,c):
    tag=c['case']
    opp='R' if int(c['plan'])==1 else 'A'
    major='A' if opp=='R' else 'R'
    delta=time(base)-time(r)
    reference=time(base)-time(dense)
    primary=sum(int(r[k+'_total']) for k in 'ARC')
    baseline=sum(int(base[k+'_total']) for k in 'ARC')
    onset=int(c['onset'])
    alert=int(r['first_new_alert'])
    j,b=('j_peak','b_peak') if major=='A' else ('r_j_peak','R_peak')
    blocked='blocked_at_j' if major=='A' else 'r_blocked'
    co='both_full' if major=='A' else 'r_both'
    def tail(stream):
        k=stream+'_p95'
        return ratio(changes(r,base,k),int(base[k]))
    a=dict(city=city,case=tag,scenario=c['scenario'],seed=int(c['seed']),policy=r['policy'],
           sites=int(r['sites']),n=int(r['trips']),fixed_s=time(base),policy_s=time(r),saved_s=delta,
           saved_pct=ratio(delta,time(base)),arterial_fixed=baseline,arterial_s=primary,dense_saved_s=reference,
           waiting_saved=changes(base,r,'waiting'),driving_saved=changes(base,r,'driving'),
           major=major,major_s_saved=changes(base,r,major+'_total'),opposite_s_saved=changes(base,r,opp+'_total'),
           branch_s_saved=changes(base,r,'C_total'),background_s_saved=changes(base,r,'H_total'),
           opposite_tail_pct=tail(opp),branch_tail_pct=tail('C'),j_delta=changes(r,base,j),b_delta=changes(r,base,b),
           j_blocked_delta=changes(r,base,blocked),cofull_delta=changes(r,base,co),residual_delta=changes(r,base,'remaining'),
           incident=int(onset>=0),new_alert=int(alert>=0),lag=alert-onset if alert>=0 else '',
           joint_coverage=ratio(int(r['pair_windows']),int(r['request_windows'])))
    a.update((k,int(r[k])) for k in KEYS)
    a.update((k,float(r[k]) if r[k] else '') for k in ('fill_mae','entry_mae','exit_mae','queue_mae'))
    check(a['saved_s']==a['waiting_saved']+a['driving_saved']==sum(a[k+'_s_saved'] for k in
          ('major','opposite','branch','background')),'Time decomposition')
    if alert>=0:check(onset>=0 and 0<a['lag']<=int(c['until'])-onset,'Alert onset')
    return a


def interval(items):
    # Seeds are the experimental unit. A resample keeps all maps and scenarios together.
    clusters=defaultdict(lambda:[0,0])
    for r in items:
        c=clusters[r['seed']]
        c[0]+=r['saved_s'];c[1]+=r['fixed_s']
    values=np.array([clusters[k] for k in sorted(clusters)],float)
    if len(values)<8:return '',''
    rng=np.random.default_rng(216201)
    samples=values[rng.integers(len(values),size=(5000,len(values)))].sum(axis=1)
    limits=np.quantile(100*samples[:,0]/samples[:,1],[.025,.975])
    return [round(float(x),5) for x in limits]


def roll(group,kind,policy,items):
    tot=lambda k:sum(a[k] for a in items)
    avg=lambda k:round(float(np.mean([a[k] for a in items if a[k]!=''])),5) if any(a[k]!='' for a in items) else ''
    harmful=lambda k:sum(a[k]>10 for a in items)
    lag=[a['lag'] for a in items if a['lag']!='']
    scores=[a['saved_pct'] for a in items]
    lo,hi=interval(items)
    m=dict(group=group,scenario=kind,policy=policy,cases=len(items),seeds=len({x['seed'] for x in items}),
           requests=tot('n'),sites=avg('sites'),fixed_s=tot('fixed_s'),policy_s=tot('policy_s'),
           mean_fixed_s=round(tot('fixed_s')/tot('n'),4),mean_policy_s=round(tot('policy_s')/tot('n'),4),
           pooled_saved_pct=ratio(tot('saved_s'),tot('fixed_s')),lo=lo,hi=hi,case_mean=avg('saved_pct'),
           case_median=round(float(np.median(scores)),5),worst=min(scores),best=max(scores),
           arterial_saved_pct=ratio(tot('arterial_fixed')-tot('arterial_s'),tot('arterial_fixed')),
           reference_share_pct=ratio(tot('saved_s'),tot('dense_saved_s')) if tot('dense_saved_s')>0 else '',
           improve=sum(a['saved_s']>0 for a in items),tie=sum(a['saved_s']==0 for a in items),worse=sum(a['saved_s']<0 for a in items),
           opposite_harms=harmful('opposite_tail_pct'),branch_harms=harmful('branch_tail_pct'),
           opposite_worst=max(a['opposite_tail_pct'] for a in items),branch_worst=max(a['branch_tail_pct'] for a in items),
           agreement=ratio(tot('same'),tot('votes')),loan_recall=ratio(tot('matched'),tot('positive')),
           alarms_detected=tot('new_alert'),shock_cases=tot('incident'),median_lag=float(np.median(lag)) if lag else '',
           outside_alarms=tot('outside_alerts'))
    for col in ('waiting_saved','driving_saved','major_s_saved','opposite_s_saved','branch_s_saved','background_s_saved',
                'changes','aborts','borrowed','closing','pair_windows','request_windows','j_delta','b_delta','residual_delta',
                'remaining','j_blocked_delta','cofull_delta','blocked_at_j','r_blocked','both_full','r_both','queue_s'):
        m[col]=tot(col)
    for col in ('fill_mae','entry_mae','exit_mae','queue_mae','peak_queue'):m[col]=avg(col)
    return m


def dump(path,items):
    write_csv(path,list(items[0]),(a.values() for a in items))


def summarize(result,scheduled,micro,out,dev):
    targets=('fix',) if dev else CITIES
    verified={r['map']:r for r in json.loads((out/'audit.json').read_text(encoding='utf8'))}
    check(set(verified)==set(targets),'Scope of checked data')
    all_items=[]
    for city in targets:
        d=result/city
        dest=out/city
        dest.mkdir(exist_ok=True,parents=True)
        for origin,name,code in ((d,'runs.csv','results'),(d,'changes.csv','gates'),(scheduled/city,'cases.csv','cases_sha')):
            check(verified[city][code]==digest(origin/name),'Unverified scores')
            shutil.copyfile(origin/name,dest/name)
        cases={a['case']:a for a in rows(dest/'cases.csv')}
        table={(r['case'],r['policy']):r for r in rows(dest/'runs.csv')}
        for tag,info in cases.items():
            for p in POLICIES:
                all_items.append(effect(city,table[tag,p],table[tag,'fixed'],table[tag,'dense'],info))
    dump(out/'paired.csv',all_items)
    groups=defaultdict(list)
    for item in all_items:
        for group in ([item['city']] if dev else [item['city'],'all_new_seeds']+(['transfer'] if item['city']!='fix' else [])):
            for kind in ('all',item['scenario']):
                groups[group,kind,item['policy']].append(item)
    results=[roll(*key,items) for key,items in sorted(groups.items())]
    dump(out/'effects.csv',results)
    top=[r for r in results if r['scenario']=='all']
    dump(out/'overview.csv',top)
    print('cases',len(all_items)//len(POLICIES),'policies',len(POLICIES))
    for r in top:
        if r['policy'] in ('topo2','topo3','clock','dense','local','rand2','rand3') and r['group'] in ('fix','transfer'):
            print(*[r[k] for k in ('group','policy','pooled_saved_pct','case_mean','agreement','opposite_harms','branch_harms','worse')])
    if micro:
        check(json.loads((out/'micro.json').read_text(encoding='ascii'))['rows']==digest(micro/'runs.csv'),'Unverified micro')
        shutil.copyfile(micro/'runs.csv',out/'sumo.csv')
        micro_summary(out)


def micro_summary(out):
    arms=defaultdict(dict)
    for r in rows(out/'sumo.csv'):arms[r['scene'],r['policy']][r['seed']]=r
    results=[]
    for (scene,policy),v in sorted(arms.items()):
        ref=arms[scene,'fixed']
        check(v.keys()==ref.keys(),'Unpaired micro cases')
        total=lambda d,k:sum(float(a[k]) for a in d.values())
        tail=lambda arm:sum(float(r[arm+'_p95'])>1.1*float(ref[k][arm+'_p95']) for k,r in v.items())
        calc=lambda d,key:total(d,key)/total(d,'requested')
        fixed=calc(ref,'total_s');cost=calc(v,'total_s')
        results.append(dict(scene=scene,policy=policy,seeds=len(v),trips=int(total(v,'requested')),
             fixed_mean=round(fixed,5),mean=round(cost,5),saving=ratio(fixed-cost,fixed),
             changes=int(total(v,'changes')),borrowed=int(total(v,'borrowed')),
             reverse_harms=tail('R'),branch_harms=tail('C'),
             worse=sum(float(r['total_s'])>float(ref[k]['total_s']) for k,r in v.items()),
             stopped_b=total(v,'b_wait_s'),stopped_c=total(v,'c_wait_s')))
    dump(out/'sumo-summary.csv',results)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('result',type=Path)
    ap.add_argument('scheduled',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--micro',type=Path)
    ap.add_argument('--dev',action='store_true')
    a=ap.parse_args()
    summarize(a.result,a.scheduled,a.micro,a.out,a.dev)
