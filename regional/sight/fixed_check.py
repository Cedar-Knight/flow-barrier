"""Post-registration sensitivity check. The primary estimator is unchanged.

For each request tape the five paired fixed strips are five measurements,
not five independent seeds. Use their mean as a common scale solely to
separate a method's active travel time from variability on the fixed strips.
"""
from __future__ import annotations
from collections import defaultdict
from itertools import product
from statistics import mean
import argparse
from pathlib import Path
import json
from replicate import HERE,DATA,METHODS,PROFILES,read,ensure,close,rows,fingerprint

LOCK=HERE/'matrix.json'
DST=HERE/'evidence/fixed_check.json'


def get(until):
    tapes=defaultdict(dict);proof={}
    for job in read(LOCK)['jobs']:
        if job['index']>until:continue
        name=job['name'];path=DATA/name
        report=read(path/'verified.json')[name]
        proof[name]=fingerprint(path/'verified.json')
        for i,(spec,entry) in enumerate(zip(job['cases'],report['rounds'],strict=True),1):
            b=job['index'];m=spec['method'];p=spec['profile']
            ensure(entry['seed']==job['seed'] and entry['number']==i and entry['profile']==p,'incorrect trial')
            home=path/f'run-{i:02d}-{p}'
            for fn in ('result','trips'):ensure(fingerprint(home/(fn+'.csv'))==entry['files'][fn],'trial changed')
            result=rows(home/'result.csv')
            trips=rows(home/'trips.csv')
            values={}
            for summary in result:
                arm=summary['policy']
                current=sorted([v for v in trips if v['policy']==arm],key=lambda v:int(v['id']))
                n=len(current);tot=sum(int(v['finish'])-int(v['request']) for v in current)
                ensure(tot==int(summary['total_frames']) and n==int(summary['trips']),'recomputed time')
                values[arm]=tot
            ensure((values['fixed'],values['tidal'],n)==(entry['base_frames'],entry['active_frames'],entry['trips_per_arm']),'time mismatch')
            first=entry['loans'][0] if entry['loans'] else None
            ensure(m not in tapes[b,p],'reused method')
            tapes[b,p][m]=dict(block=b,seed=job['seed'],method=m,profile=p,base=values['fixed'],active=values['tidal'],
                              n=n,slot=entry['slot'],tape=entry['tape'],closing=first[2] if first else None,
                              opens=first[5] if first else None,session=name,number=i)
    for trial in tapes.values():
        ensure(set(trial)==set(METHODS) and len({v['tape'] for v in trial.values()})==1,'request mismatch')
    ensure(len(tapes)==until*3,'missing trial')
    return tapes,proof


def rescale(cases):
    # Pool total frame counts before division. Mean, lower and upper refer
    # to fixed time per tape, so every method uses exactly the same control.
    low=sum(min(m['base'] for m in q.values()) for q in cases)
    high=sum(max(m['base'] for m in q.values()) for q in cases)
    common=sum(sum(m['base'] for m in q.values()) for q in cases)/len(METHODS)
    n=sum(q['centre']['n'] for q in cases)
    c={};loop=sum(q['loops']['active'] for q in cases)
    for key in METHODS:
        f=sum(q[key]['base'] for q in cases)
        a=sum(q[key]['active'] for q in cases)
        c[key]=dict(fixed=f/n,active=a/n,gain=1-a/f,common_gain=1-a/common,vs_counters=(a-loop)/n,
                    min_gain=1-a/low,max_gain=1-a/high)
        if low>loop:
            c[key].update(common_retention=(common-a)/(common-loop),
               retention_envelope=sorted([(low-a)/(low-loop),(high-a)/(high-loop)]))
    return dict(fixed=common/n,minimum=low/n,maximum=high/n,n=n,methods=c)


def band(values):
    values=sorted(values)
    def q(p):
        t=(len(values)-1)*p
        base=int(t);d=t-base
        return values[base]+d*(values[min(base+1,len(values)-1)]-values[base])
    return [q(.025),q(.975)]


def analyze(n):
    all_tapes,proof=get(n)
    peaks=[all_tapes[b,p] for b in range(1,n+1) for p in PROFILES[:2]]
    trials=[]
    for (b,p),q in sorted(all_tapes.items()):
        trial=q['centre']
        item=dict(block=b,seed=trial['seed'],profile=p,tape=trial['tape'],count=trial['n'])
        for arm in ('base','active'):
            vals={k:v[arm]/v['n'] for k,v in q.items()}
            item[arm]=vals
            item[arm+'_spread']=max(vals.values())-min(vals.values())
        item.update(also_central=q['random']['slot']==trial['slot'])
        if item['also_central']:
            l,r=q['centre'],q['random']
            ensure(l['slot']==r['slot']==2,'duplicate camera location')
            item['repeat']=dict(
                same_trigger=l['closing']==r['closing'],fixed_delta=(l['base']-r['base'])/l['n'],
                active_delta=(l['active']-r['active'])/l['n'],
                paired_difference=r['active']/r['base']-l['active']/l['base'],
                common_difference=(r['active']-l['active'])/mean(k['base'] for k in q.values()),
                opening_centre=l['opens'],opening_drawn=r['opens'])
        trials.append(item)
    reference=rescale(peaks)
    proxies={k:[] for k in METHODS};gap=[]
    for keys in product(range(1,n+1),repeat=n):
        draw=rescale([all_tapes[k,p] for k in keys for p in PROFILES[:2]])['methods']
        for k in METHODS:
            if 'common_retention' in draw[k]:proxies[k].append(draw[k]['common_retention'])
        gap.append(draw['centre']['common_gain']-draw['random']['common_gain'])
    z=reference['methods']
    for k,v in proxies.items():
        if len(v)==len(gap):z[k]['common_retention_band']=band(v)
    ratios=dict(difference=z['centre']['gain']-z['random']['gain'],
           common_difference=z['centre']['common_gain']-z['random']['common_gain'],
           common_difference_band=band(gap),samples=len(gap))
    varied=[t['base_spread'] for t in trials if t['profile']!='Balanced']
    flat=[t['base_spread'] for t in trials if t['profile']=='Balanced']
    return dict(matrix=fingerprint(LOCK),source=fingerprint(Path(__file__)),trials=trials,sessions=proof,
               fixed_variation=dict(peak_mean=mean(varied),peak_max=max(varied),flat_mean=mean(flat),flat_max=max(flat)),
               peaks=reference,draw=ratios)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--until',type=int,choices=range(1,6),default=5)
    p.add_argument('--write',action='store_true')
    a=p.parse_args()
    result=analyze(a.until)
    ensure(a.until==5 or not a.write,'incomplete')
    print(result['fixed_variation'],result['draw'])
    for k,v in result['peaks']['methods'].items():
        print(k,*[f'{v[f]:.5f}' for f in ('fixed','active','gain','common_gain','common_retention')])
    for trial in result['trials']:
        if trial['also_central']:print('Repeated site',trial['profile'],trial['repeat'])
    if a.until<5:return
    locked=read(HERE/'evidence/results.json')
    ensure(all(v==locked['sessions'][k]['verified'] for k,v in result['sessions'].items()),'different sessions')
    ensure(sum(t['also_central'] for t in result['trials'])==3,'single-site duplicate')
    for k,v in result['peaks']['methods'].items():
        report=locked['methods']['Peaks']['methods'][k]
        close(v['gain'],report['saving'],'primary estimate')
        close(v['fixed'],report['fixed'],'control time')
        close(v['active'],report['active'],'adaptive time')
    if a.write and not DST.exists():
        with DST.open('x',encoding='utf8',newline='\n') as f:
            json.dump(result,f,indent=2,allow_nan=False,sort_keys=True)
            f.write('\n')
    ensure(read(DST)==result,'sensitivity report')


if __name__=='__main__':main()
