"""Retain the small inputs for the revised English note. Full traces stay in evidence."""
import csv
import json
from statistics import mean
import argparse
from generate import HERE,WORK,RENEWED,sha

TARGET=HERE/'evidence'


def require(test):
    if not test:raise ValueError('Changed data in 2.1 report')


def table(target,name,items):
    dest=target/(name+'.csv')
    if not dest.exists():
        with dest.open('x',encoding='ascii',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(items[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(items)
    with dest.open(encoding='ascii',newline='') as f:
        require(list(csv.DictReader(f))==[{k:str(v) for k,v in r.items()} for r in items])


def build(fresh=False):
    target=TARGET/'repeat' if fresh else TARGET
    work=RENEWED/'build/regional/show' if fresh else WORK
    summary=json.loads((target/'results.json').read_text('ascii'))
    name=summary['source']
    factors={}
    runs=[]
    for key,item in summary['runs'].items():
        source=work/name/key
        folder=target/name/key
        folder.mkdir(parents=True,exist_ok=True)
        for part in ('trips.csv','result.csv','changes.csv','setup.csv'):
            published=folder/part
            if not published.exists():
                require(sha(source/part)==item['record'][part])
                with published.open('xb') as f:f.write((source/part).read_bytes())
            require(sha(published)==item['record'][part])
        cfg=item['setup']
        profile=cfg['profile']
        fixed,tidal=item['fixed'],item['tidal']
        n=fixed['trips']
        key=cfg['policy'],cfg['mechanism']
        with (folder/'changes.csv').open(encoding='utf-8-sig',newline='') as f:
            closed=[int(c['opened'])-int(c['closed']) for c in csv.DictReader(f)]
        factors.setdefault(key,[]).append((item,closed))
        runs.append(dict(session=name,role='factorial',round=cfg['round'],profile=profile,control=key[0],
            device=key[1],trips_per_arm=n,fixed_mean=fixed['total_frames']/n,tidal_mean=tidal['total_frames']/n,
            fixed_peak=fixed['peak_waiting'],tidal_peak=tidal['peak_waiting'],gain_pct=item['saving']*100,
            borrowed=tidal['borrowed'],switches=tidal['swaps']))
    table(target,'rounds',runs)
    groups=[]
    for (policy,mechanism),batch in factors.items():
        peak=[r for r,closed in batch if r['setup']['profile']!='Balanced']
        closures=[c for r,closed in batch for c in closed]
        require(len(peak)==2 and len(closures)==4 and len(batch)==3)
        def total(k,field):return sum(r[k][field] for r in peak)
        def reverse(k):return sum(r[k]['out_frames' if r['setup']['profile']=='Morning' else 'in_frames'] for r in peak)
        def delta(field):return (total('tidal',field)-total('fixed',field))/total('fixed','trips')
        groups.append(dict(control=policy,device=mechanism,motion_frames=peak[0]['setup']['transfer'],
             mean_closed=mean(closures),entry_delta=delta('entry_frames'),road_delta=delta('road_frames'),
             gain_pct=100*(1-total('tidal','total_frames')/total('fixed','total_frames')),
             reverse_pct=100*(reverse('tidal')/reverse('fixed')-1)))
    table(target,'factorial',groups)
    print(len(runs),'records and',len(groups),'matched comparisons')


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--fresh',action='store_true')
    build(cli.parse_args().fresh)
