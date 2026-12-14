"""Paired native game measurements. The 5 units of replication are request seeds."""
from __future__ import annotations
import argparse
from collections import Counter
import itertools
import json
from statistics import median
import numpy as np
from design import HERE,LOCK,WORK,PROFILES,METHODS,read
from verify import rows,check,sha,END
import shutter
from records import write_csv,to_json

BOOT=np.asarray(list(itertools.product(range(5),repeat=5)),int)
SETTINGS=['Peaks','Morning','Evening','Balanced','All']


def get_runs(plan,until=5):
    out=[];match={};logs={}
    for job in plan['jobs']:
        if job['index']>until:continue
        name=job['name']
        path=WORK/name
        cohort=json.loads((path/'verified.json').read_text())[name]
        provenance=json.loads((path/'provenance.json').read_text())
        check(provenance['plan']==sha(LOCK),'plan drift')
        current=path/'shutter/summary.json'
        reference=json.loads(current.read_text()) if current.exists() else None
        check((job['design']=='counters')==(reference is None),'wrong reference type')
        logs[name]=dict(provenance=sha(path/'provenance.json'),verified=sha(path/'verified.json'),
            shutter=sha(current) if reference else None,diagnostics=provenance['diagnostics'])
        if reference:check(reference['source']['optical.csv']==cohort['optical'],'sensor and actuator logs disagree')
        for i,(spec,r) in enumerate(zip(job['cases'],cohort['rounds'],strict=True),1):
            check(r['number']==i and r['profile']==spec['profile'] and r['sites']==spec['size'] and
                  r['seed']==job['seed'] and not r['interruption'] and not r['blackout'],'incorrect case')
            arm=(job['index'],r['profile'])
            check(match.setdefault(arm,r['tape'])==r['tape'],'request schedule changed')
            desired={'Morning':3,'Evening':1,'Balanced':2}[r['profile']]
            actions=r['loans']
            grants=[c for c in actions if c[1]!=2]
            correct=[c for c in grants if c[1]==desired]
            timely=[c for c in correct if c[5]<3072]
            restored=[c for c in actions if c[1]==2]
            case=dict(block=job['index'],method=spec['method'],first_close=grants[0][2] if grants else None,
                first_open=grants[0][5] if grants else None,registered=len(grants),requested_correct=len(correct),
                opposite_or_flat=len(grants)-len(correct),timely=int(bool(timely)),late=int(bool(correct) and not timely),
                stayed=int(not grants),forced=sum(c[2]>=END for c in restored),
                timely_return=sum(c[2]<END for c in restored),**r)
            if reference:case['obs']=reference['rounds'][str(i)]
            out.append(case)
    for i in range(1,until+1):
        for p in PROFILES:
            methods=[r['method'] for r in out if r['profile']==p and r['block']==i]
            check(sorted(methods)==sorted(METHODS),'block incomplete')
    check(len(set(match.values()))==3*until,'repeated request jitter')
    return out,logs


def sample(entries):
    denom=sum(r['base_frames'] for r in entries)
    test=sum(r['active_frames'] for r in entries)
    def tally(k):return sum(r[k] for r in entries)
    def avg(k):return tally(k)/len(entries)
    n=tally('trips_per_arm')
    def per_trip(k):return sum(r[k]*r['trips_per_arm'] for r in entries)/n
    gaps=[r['first_open'] for r in entries if r['first_open'] is not None]
    result=dict(pairs=len(entries),n=n,completed=n*2,base_frames=denom,active_frames=test,
            fixed=denom/n,active=test/n,saving=1-test/denom,mean_difference=(denom-test)/n,
            peak_before=avg('peak_before'),peak_after=avg('peak_after'),
            peak_range_before=[min(r['peak_before'] for r in entries),max(r['peak_before'] for r in entries)],
            peak_range_after=[min(r['peak_after'] for r in entries),max(r['peak_after'] for r in entries)],
            improved=sum(r['saving']>0 for r in entries),worse=sum(r['saving']<0 for r in entries),
            min_gap=min(r['min_gap'] for r in entries),lateral_min=min(r['min_side'] for r in entries),
            closure_cost=tally('lost'),mean_lost=tally('lost')/max(1,tally('swaps')),
            median_open=median(gaps) if gaps else None,observed_rows=tally('rows'),
            usable_share=tally('usable')/tally('steps'),**{k:tally(k) for k in (
            'swaps','borrowed','registered','requested_correct','timely','late','stayed','forced',
            'timely_return','opposite_or_flat','steps','usable')})
    for which in ('entry','travel'):
        for when in ('before','after'):result[which+'_'+when]=per_trip(which+'_'+when)
        result[which+'_change']=result[which+'_before']-result[which+'_after']
    check(abs(result['mean_difference']-result['entry_change']-result['travel_change'])<1e-6,'trip split')
    opposite=[c for c in entries if c['profile']!='Balanced']
    if opposite:
        ratios=[r['opposite_p95_ratio'] for r in opposite]
        def group(way):
            return sum(c[way+('_out' if c['profile']=='Morning' else '_in')]['total'] for c in opposite)
        result.update(opposite_pairs=len(opposite),opposite_mean_ratio=group('tidal')/group('fixed'),
                 opposite_p95_max=max(ratios),opposite_p95_median=median(ratios),p95_cost=sum(x>1.1 for x in ratios))
    if 'obs' in entries[0]:
        totals=Counter()
        for r in entries:
            for k in ('windows','volume','volume_abs','stock_abs','queue_abs','agreed','trials','changes','matched',
                      'requests','correct','both_usable'):totals[k]+=r['obs'][k]
        result['optical']=dict(**totals,frames=tally('packets'),wape=totals['volume_abs']/totals['volume'],
             stock_mae=totals['stock_abs']/totals['windows'],queue_mae=totals['queue_abs']/totals['windows'],
             agreement=totals['agreed']/totals['trials'],action_agreement=totals['matched']/totals['changes'] if totals['changes'] else None,
             request_precision=totals['correct']/totals['requests'] if totals['requests'] else None,
             median_round_cadence=median(r['frame_p50'] for r in entries),median_round_p95=median(r['frame_p95'] for r in entries))
    return result


def bounds(samples):
    a=np.asarray(samples,dtype=float)
    return [float(v) for v in np.percentile(a,[2.5,97.5])]


def conclusions(data):
    table={}
    for group in SETTINGS:
        when={'Peaks':PROFILES[:2],'All':PROFILES}.get(group,[group])
        per_run={};body={}
        for method in METHODS:
            q=[r for r in data if r['profile'] in when and r['method']==method]
            entry=sample(q)
            def by(k):return np.array([sum(r[k] for r in q if r['block']==i) for i in range(1,6)])
            left=by('base_frames');right=by('active_frames')
            savings=1-right[BOOT].sum(axis=1)/left[BOOT].sum(axis=1)
            per_run[method]=savings
            body[method]=dict(**entry,band=bounds(savings),seed_savings=(1-right/left).tolist())
        difference=per_run['centre']-per_run['random']
        reference=per_run['loops']
        positive=reference>0
        comparisons=dict(centre_less_random=body['centre']['saving']-body['random']['saving'],
                         difference_band=bounds(difference),resamples=len(BOOT),positive_reference=int(positive.sum()))
        if group not in ('Balanced','All') and body['loops']['saving']>0 and positive.all():
            for method in METHODS[:-1]:
                body[method]['retention']=body[method]['saving']/body['loops']['saving']
                body[method]['retention_band']=bounds(per_run[method]/reference)
        table[group]=dict(methods=body,comparison=comparisons)
    return table


def sensor_latency(data):
    # Every delivered image contributes, regardless of decision confidence.
    sessions={r['session'] for r in data if 'obs' in r}
    which={(r['session'],r['number']):r['method'] for r in data}
    by={k:[] for k in METHODS if k!='loops'}
    for name in sorted(sessions):
        for row in rows(WORK/name/'optical.csv'):
            key=which[name,int(row['round'])]
            if float(row['model_ms'])>=0:by[key].append([float(row[k]) for k in ('model_ms','wall_ms')])
    result={}
    for k,m in by.items():
        values=np.array(m)
        check(len(values)==sum(c['valid_rgb'] for c in data if c['method']==k),'timing length')
        result[k]=dict(valid=len(m),processing=np.percentile(values[:,0],[50,95]).tolist(),
                       transport=np.percentile(values[:,1],[50,95]).tolist())
    return result


def export(data,logs,dest):
    table=conclusions(data)
    dest.mkdir(parents=True,exist_ok=False)
    fields='block seed session number method profile measurement sites slot trips_per_arm base_frames active_frames baseline active saving peak_before peak_after entry_before entry_after travel_before travel_after opposite_mean_ratio opposite_p95_ratio first_close first_open registered timely late stayed forced timely_return opposite_or_flat swaps borrowed lost usable steps packets valid_rgb frame_p50 frame_p95 infer_p50 infer_p95 pipe_p50 pipe_p95 age_p50 age_p95 min_gap min_side tape'.split()
    extra='wape stock_mae queue_mae trials agreed changes matched requests correct'.split()
    write_csv(dest/'pairs.csv',fields+extra,
           [[r.get(k) for k in fields]+[r.get('obs',{}).get(k) for k in extra] for r in data])
    write_csv(dest/'switches.csv','block session number method profile old new closed cleared inverted opened',
           [[r['block'],r['session'],r['number'],r['method'],r['profile'],*c] for r in data for c in r['loans']])
    main='pairs n fixed active saving peak_before peak_after entry_change travel_change opposite_mean_ratio opposite_p95_max p95_cost swaps borrowed timely late stayed forced median_open usable_share retention'.split()
    write_csv(dest/'estimates.csv',['group','method']+main+['low','high','retention_low','retention_high'],
              [[group,k]+[v.get(m) for m in main]+v['band']+v.get('retention_band',[None,None])
               for group,cohort in table.items() for k,v in cohort['methods'].items()])
    to_json(dest/'results.json',dict(matrix=sha(LOCK),sessions=logs,methods=table,latency=sensor_latency(data),
              files={p.name:sha(p) for p in dest.glob('*.csv')},code=sha(Path(__file__))))
    for name,stats in table['Peaks']['methods'].items():
        print(name,stats['n'],'gain %.3f%%'%(100*stats['saving']),stats['band'],'on time',stats['timely'],
              'max P95 change %.3f%%'%((stats['opposite_p95_max']-1)*100),flush=True)
    print(table['Peaks']['comparison'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    a=p.parse_args()
    export(*get_runs(read()),a.out)
