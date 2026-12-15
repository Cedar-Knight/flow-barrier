"""Offline advisory persistence and lead time from the fixed holdout records."""
import csv
from hashlib import sha256
from pathlib import Path
import json

E=Path(__file__).resolve().parents[1]/'evidence'
DATA=E/'eyes'/'sparse'
STEP=128
ARMS=['long04','dryT1','westT1']

def load(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def save(p,items):
    with p.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,list(items[0]),lineterminator='\n')
        w.writeheader();w.writerows(items)

def check(ok,text):
    if not ok:raise ValueError(text)

def persist(values,periods):
    check(periods in (1,2),'Unknown persistence check')
    result=[]
    previous=None
    for x in values:
        check(x in (None,1,-1,0),'Invalid vote')
        result.append(x if x is None or x==previous or periods==1 else 0)
        previous=x
    return result

def episodes(labels):
    start=0
    while start<len(labels):
        d=labels[start]
        check(d in (1,-1,0),'Reference must be complete')
        stop=start+1
        while stop<len(labels) and labels[stop]==d:stop+=1
        if d:yield start,stop,d
        start=stop

def measure(ticks,labels,estimated,lags,keys):
    n=len(labels)
    check(n==len(ticks)==len(estimated)>0 and all(y-x==STEP for x,y in zip(ticks,ticks[1:])),'Clock gap')
    check(all(x in (1,-1,0,None) for x in estimated),'Observation class')
    spans=list(episodes(labels))
    records=[]
    for start,stop,sign in spans:
        success=next((i for i in range(start,stop) if estimated[i]==sign),None)
        hit=success is not None
        future=ticks[stop-1]-ticks[success] if hit else None
        records.append(dict(**keys,sign=sign,first_poll=ticks[start],last_poll=ticks[stop-1],
            polls=stop-start,left_edge=int(start==0),right_edge=int(stop==n),
            first_match=ticks[success] if hit else None,lag=ticks[success]-ticks[start] if hit else None,
            remaining_ticks=future,**{'covers_'+arm:int(hit and future>=lag) for arm,lag in lags.items()}))
    correct=sum(e==x and x!=0 for e,x in zip(estimated,labels))
    reverse=sum(e==-x and x!=0 for e,x in zip(estimated,labels))
    false=sum(e in (-1,1) and x==0 for e,x in zip(estimated,labels))
    called=sum(e in (-1,1) for e in estimated)
    check(correct+reverse+false==called,'Unaccounted for recommendation')
    summary=dict(**keys,windows=n,neutral=labels.count(0),missing=estimated.count(None),
        active=n-labels.count(0),calls=called,correct_active=correct,reverse=reverse,false_action=false,
        precision_pct=round(100*correct/called,3) if called else None,
        all_correct=sum(x==e for x,e in zip(labels,estimated)),episodes=len(records),
        observed_max_ticks=STEP*max((r['polls'] for r in records),default=0),
        detected=sum(r['first_match'] is not None for r in records),
        max_remaining=max((r['remaining_ticks'] for r in records if r['remaining_ticks'] is not None),default=None),
        **{'covers_'+arm:sum(r['covers_'+arm] for r in records) for arm in lags})
    return summary,records

def main():
    controls={r['run']:r for r in load(E/'street'/'exchange_times.csv') if r['run'] in ARMS}
    waits={k:int(controls[k]['start_to_open']) for k in ARMS}
    check(all(x>0 and int(controls[k]['open'])-int(controls[k]['ask'])==x for k,x in waits.items()),'Missing opening interval')
    summaries=[];results=[]
    frozen=DATA/'frozen.json'
    chosen=json.loads(frozen.read_text())['selected']['0']
    selected='slots_'+''.join(map(str,chosen))
    for meta in (frozen,DATA/'holdout.json'):
        m=json.loads(meta.read_text())
        path=DATA/(m['run']+'_votes.csv')
        if meta!=frozen:check(m['frozen']==sha256(frozen.read_bytes()).hexdigest() and chosen==m['selected']['0'],'Changed ranking')
        check(m['votes']==sha256(path.read_bytes()).hexdigest(),'Changed original predictions')
        data=load(path)
        ticks=[int(r['end']) for r in data]
        check(len(ticks)==94 and ticks[0]==m['begin_exclusive']+384 and ticks[-1]==m['end'],'Unexpected sample')
        predictions={'selected':selected,'ends':'slots_01','all':'slots_01234','neutral':None}
        for policy,key in predictions.items():
            raw=[(int(r[key]) if r[key] else None) if key else 0 for r in data]
            for k in ([1,2] if key else [1]):
                calls=persist(raw,k)
                labels=[int(r['ref']) for r in data]
                summary,trace=measure(ticks,labels,calls,waits,dict(run=m['run'],views=policy,persistence=k))
                summaries.append(summary);results.extend(trace)
                if policy=='selected':
                    print(m['run'],k,'polls  hit/issued/active',summary['correct_active'],summary['calls'],summary['active'],
                          'episodes',summary['episodes'],'max ticks',summary['observed_max_ticks'],'remaining',summary['max_remaining'])
    save(DATA/'horizons.csv',summaries)
    if results:save(DATA/'episodes.csv',results)

if __name__=='__main__':main()
