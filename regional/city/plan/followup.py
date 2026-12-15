"""Scale observed two-direction pressure against achieved exchange durations."""
from collections import defaultdict
import json
from persistence import HERE,RUNS,EVID,WIDTH,survey,longest,check,rows,write_csv,digest
from audit import to_json

BINS=128
KEYS=('site','direction','origin','destination','screen','legs')

def intervals(records):
    result=[];start=None
    for index,r in enumerate(records):
        check(r['end']==WIDTH*(index+1),'Disjoint intervals')
        if r['margin']>=1 and r['receiver']==1:
            if start is None:start=index*WIDTH
        elif start is not None:
            result.append((start,index*WIDTH))
            start=None
    if start is not None:result.append((start,len(records)*WIDTH))
    return result

def export(path,records):
    check(records,'No output '+str(path))
    write_csv(path,list(records[0]),(list(r.values()) for r in records))

def build():
    path=EVID/'street'
    cases=list(rows(path/'study.csv'))
    labels=[r['control'] for r in cases]
    check(labels==['shadow05','dryC1','westC1'],'All no-loan pairs required')
    a={r['run']:int(r['start_to_open']) for r in rows(path/'exchange_times.csv') if r['run'] in {q['trial'] for q in cases}}
    check(len(a)==3,'Missing request times')
    limits=[2*WIDTH+x+WIDTH for x in sorted(a.values())]
    cache=json.loads((EVID/'view/long04-shadow05/maps.json').read_text())
    chains=list(rows(HERE/'streets.csv'))
    check(len(chains)==35,'Original chains')
    exposure={};summaries=[];records=[];groups=defaultdict(list);spells=[]
    for label in labels:
        info=json.loads((path/label/'account.json').read_text())
        check(info['mode']=='signal_control' and info['screen_result']=='control' and info['signals'] and
              not info['opened'] and info['planned']==info['scanned_to']==BINS*WIDTH,'No-loan control')
        baseline=json.loads((path/label/'audit.json').read_text())
        scores,history=survey(RUNS/label,baseline,cache.get(label),chains,BINS,exposure)
        check(len(scores)==70 and len(history)==BINS*len(scores),'Full chain coverage')
        records.extend(history);summaries.extend(scores)
        for i,r in enumerate(scores):
            bins=history[i*BINS:(i+1)*BINS]
            series=intervals(bins)
            check(max((hi-lo for lo,hi in series),default=0)==r['one_with_receiver'],'Run length disagreement')
            groups[tuple(r[k] for k in KEYS)].append((r,bins))
            for lo,hi in series:
                spells.append(dict(run=label,site=r['site'],direction=r['direction'],start_exclusive=lo,end=hi,
                        ticks=hi-lo,left_censored=int(lo==0),right_censored=int(hi==WIDTH*BINS)))
        print(label,exposure[label]['within_4m'],max(t['one_with_receiver'] for t in scores),flush=True)
    check(len(groups)==70,'Change in candidate geometry')
    table=[]
    for key,values in groups.items():
        check([r['run'] for r,h in values]==labels,'Control order')
        runs={r['run']:r['one_with_receiver'] for r,h in values}
        synchronous=longest([all(x['margin']>=1 and x['receiver']==1 for x in row)
                        for row in zip(*(h for r,h in values),strict=True)])
        duration=min(runs.values())
        table.append(dict(**dict(zip(KEYS,key)),**runs,common_scale=duration,synchronous=synchronous,
                          min_wait=int(duration>=limits[0]),median_wait=int(duration>=limits[1]),
                          max_wait=int(duration>=limits[2])))
    dest=EVID/'siting'/'controls'
    dest.mkdir(exist_ok=True,parents=True)
    for name,data in [('durations',table),('histories',records),('periods',spells),('roads',summaries)]:
        export(dest/(name+'.csv'),data)
    to_json(dest/'audit.json',dict(sources=exposure,times=a,levels=limits,period=WIDTH,bins=BINS,
           definition=digest(HERE/'followup.md'),chains=digest(HERE/'streets.csv'),
           files={p.name:digest(p) for p in dest.glob('*.csv')}))
    print('planning horizons',limits)
    for label,s in [('all',table),('eligible',[r for r in table if r['screen']=='test']),('study',[r for r in table if r['site']==3])]:
        h=max(s,key=lambda r:r['common_scale'])
        print(label,len(s),h['site'],h['direction'],h['common_scale'],max(r['synchronous'] for r in s),
              [sum(r[k] for r in s) for k in ('min_wait','median_wait','max_wait')])

if __name__=='__main__':build()
