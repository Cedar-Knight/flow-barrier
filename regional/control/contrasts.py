"""Secondary paired comparisons on existing records. Never changes policy inputs."""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

BASE=Path(__file__).resolve().parents[1]
PAIRS=[('topo2',p) for p in ('fixed','rand2','draw2','local','clock','dense')]+[
       ('topo3',p) for p in ('fixed','rand3','draw3','topo2','dense')]


def read(path):
    with path.open(encoding='ascii',newline='') as f:
        return list(csv.DictReader(f))


def verify(ok, msg):
    if not ok:
        raise ValueError(msg)


def percent(num,denom):
    return round(100*num/denom,5) if denom>0 else ''


def write_table(path,rows):
    with path.open('w',encoding='ascii',newline='') as f:
        out=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
        out.writeheader()
        out.writerows(rows)


def compare(frame,name,left,right):
    aggregates=defaultdict(lambda: np.zeros(3,np.int64))
    hits=losses=harm=relief=0
    for (city,case),policies in sorted(frame.items()):
        u,v=policies[left],policies[right]
        verify(u['seed']==v['seed'] and u['n']==v['n'] and u['fixed_s']==v['fixed_s'],'not matched')
        delta=int(v['policy_s'])-int(u['policy_s'])
        hits+=int(delta>0)
        losses+=int(delta<0)
        a,b=[float(x['opposite_tail_pct'])>10 for x in (u,v)]
        harm+=int(a and not b)
        relief+=int(b and not a)
        aggregates[int(u['seed'])]+=(delta,int(u['fixed_s']),int(v['policy_s']))
    grouped=np.array([s for k,s in sorted(aggregates.items())])
    n=len(grouped)
    num,ref,baseline=grouped.sum(axis=0)
    verify(n==12 and (grouped[:,1:]>0).all(),'12 test seed clusters required')
    draw=np.random.default_rng(216201).integers(n,size=(5000,n))
    boot=grouped[draw].sum(axis=1)
    lo,hi=np.quantile(100*boot[:,0]/boot[:,1],[.025,.975])
    return dict(group=name,policy=left,comparator=right,pairs=len(frame),better=hits,worse=losses,
                equal=len(frame)-hits-losses,delta_seconds=int(num),saving_vs_comparator=percent(num,baseline),
                gain_difference_pp=percent(num,ref),lo_pp=round(float(lo),5),hi_pp=round(float(hi),5),
                extra_opposite_harms=harm,avoided_opposite_harms=relief)


def analyse(src,destination):
    guard=json.loads((BASE/'control/frozen.json').read_text(encoding='ascii'))
    cities=['fix',*guard['transfer_maps']]
    by_key=defaultdict(dict)
    for row in read(src/'paired.csv'):
        key=(row['city'],row['case'])
        verify(row['policy'] not in by_key[key],'duplicate intervention')
        by_key[key][row['policy']]=row
    verify(len(by_key)==600 and all(set(t)==set(guard['policies']) for t in by_key.values()),'incomplete panel')
    verified={t['map']:t for t in json.loads((src/'audit.json').read_text())}
    costs=[]
    for city in cities:
        folder=src/city
        reports=verified[city]
        for filename,field in [('cases','cases_sha'),('runs','results'),('changes','gates')]:
            verify(hashlib.sha256((folder/(filename+'.csv')).read_bytes()).hexdigest()==reports[field],
                   'archived score file changed')
        cases=read(folder/'cases.csv')
        verify(len(cases)==120 and {(r['scenario'],int(r['seed'])) for r in cases}==
               {(s,k) for s in guard['events'] for k in guard['test']}, 'wrong transfer schedule')
        runs=read(folder/'runs.csv')
        corpus={(t['case'],t['policy']):t for t in runs}
        verify(len(runs)==len(corpus)==120*len(guard['policies']),'duplicate case')
        for case in cases:
            entries=by_key[city,case['case']]
            for policy,r in entries.items():
                other=corpus[case['case'],policy]
                total=int(other['waiting'])+int(other['driving'])
                verify(other['demand_sha']==case['demand_sha'] and other['route_sha']==case['route_sha'] and
                       r['n']==other['completed']==case['count'] and int(r['policy_s'])==total and
                       int(r['saved_s'])==int(r['fixed_s'])-total,'timing or demand mismatch')
        for policy in ['fixed','clock','local','topo1','topo2','topo3','rand2','rand3','all','dense']:
            view=[by_key[city,c['case']] for c in cases]
            arms=[v[policy] for v in view]
            def total(field,choice):
                return sum(int(x[choice][field]) for x in view)
            sites=total('sites',policy)
            costs.append(dict(city=city,policy=policy,sites=sites//len(arms),
                candidates=total('sites','dense')//len(arms),fraction_pct=percent(sites,total('sites','dense')),
                dense_share_pct=percent(total('saved_s',policy),total('saved_s','dense')),
                opposite_mean_change_pct=percent(-total('opposite_s_saved',policy),sum(
                  int(corpus[c['case'],'fixed'][('R' if c['plan']=='1' else 'A')+'_total']) for c in cases)),
                branch_mean_change_pct=percent(-total('branch_s_saved',policy),sum(
                  int(corpus[c['case'],'fixed']['C_total']) for c in cases)),
                served_at_end=sum(int(corpus[c['case'],policy]['at_end']) for c in cases),
                additional_over_j=total('j_delta',policy),additional_exits=total('b_delta',policy),
                blocked_s_change=total('j_blocked_delta',policy),cofull_s_change=total('cofull_delta',policy),
                remaining_1140=total('remaining',policy),remaining_change=total('residual_delta',policy)))
    comparisons=[]
    for scope in cities+['transfer','all_new_seeds']:
        chosen={k:r for k,r in by_key.items() if k[0]==scope or scope=='all_new_seeds' or
                scope=='transfer' and k[0]!='fix'}
        for left,right in PAIRS:
            comparisons.append(compare(chosen,scope,left,right))
    destination.mkdir(parents=True,exist_ok=False)
    write_table(destination/'contrasts.csv',comparisons)
    write_table(destination/'costs.csv',costs)
    adverse=[x for (city,_),r in by_key.items() if city!='fix' for k,x in sorted(r.items())
             if k in ('topo2','topo3','dense','local','clock') and (int(x['saved_s'])<=0 or
             float(x['branch_tail_pct'])>10 or float(x['opposite_tail_pct'])>10)]
    write_table(destination/'exceptions.csv',sorted(adverse,key=lambda r:(r['policy'],float(r['saved_pct']))))
    print(len(comparisons),'paired contrasts and',len(adverse),'ties, losses or tail harms')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('tables',type=Path)
    parser.add_argument('destination',type=Path)
    options=parser.parse_args()
    analyse(options.tables,options.destination)
