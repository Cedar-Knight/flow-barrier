"""Secondary repeatability check. This shares the fit period within a new reload."""
from statistics import fmean
import json
from sparse import (ROOT,RUNS,SLOTS,ALL,TRUTH,compare,load_fixed,decisions,rows,mean_vote,save,
                    reference,read_vehicles,pressure,check,digest,to_json,name)

def repeat():
    frozen=json.loads((ROOT/'frozen.json').read_text())
    holdout=json.loads((ROOT/'holdout.json').read_text())
    folder=RUNS/holdout['run']
    poses,settings,audit=load_fixed(folder,24576)
    check(audit==holdout['audit'] and settings==holdout['settings']==frozen['settings'] and
          holdout['frozen']==digest(ROOT/'frozen.json'),'Different source data')
    check(frozen['end']==holdout['begin_exclusive']==12288 and folder.name!=frozen['run'],'Unexpected interval')
    ticks=list(range(384,12289,128))
    data=dict(decisions(rows(folder/'optical.csv'),SLOTS,ticks))
    estimates={c:[mean_vote([data[t][i] for i in c]) for t in ticks] for c in ALL}
    exact=read_vehicles(folder)
    exact=exact[exact['t']<=12288]
    measurements={t:[] for t in ticks}
    for site in TRUTH:
        counts,events=reference(exact,poses[site],12288)
        for t in ticks:
            items=[]
            for direction in (0,1):
                window=counts[(t-128)//8:t//8,direction]
                total,slow=window.mean(axis=0)
                through=sum(t-128<u<=t for u in events[direction])
                items.append(float(pressure(2*through,total,slow)))
            measurements[t].append(items)
    truth=[mean_vote(measurements[t]) for t in ticks]
    scores={c:compare(truth,values) for c,values in estimates.items()}
    chosen=tuple(frozen['selected']['0'])
    original=list(rows(ROOT/'rank01_votes.csv'))
    check(ticks==[int(x['end']) for x in original],'Mismatched early times')
    trace=[dict(end=t,ref=truth[i],first_ref=int(original[i]['ref']),
                **{'slots_'+''.join(map(str,c)):estimates[c][i] for c in ALL}) for i,t in enumerate(ticks)]
    save(ROOT,'early_repeat_votes.csv',trace)
    tab=[]
    for c,stats in scores.items():
        random=[q for k,q in scores.items() if len(k)==len(c)]
        tab.append(dict(slots=name(c),selected=int(c==chosen),budget=len(c),**stats,
                        uniform_balanced=round(fmean(q['balanced_pct'] for q in random),5)))
    save(ROOT,'early_repeat_scores.csv',tab)
    info=dict(scope='Exploratory same early period as fitting, new reload. Scores are separate from the late holdout.',
              run=folder.name,selected=chosen,results=scores[chosen],frozen=digest(ROOT/'frozen.json'),
              primary=digest(ROOT/'holdout.json'),unchanged_reference=sum(r['ref']==r['first_ref'] for r in trace),
              same_active=sum(r['ref']==r['first_ref']!=0 for r in trace),
              votes=digest(ROOT/'early_repeat_votes.csv'),scores=digest(ROOT/'early_repeat_scores.csv'))
    to_json(ROOT/'early_repeat.json',info)
    print(info['results'],info['unchanged_reference'],info['same_active'])

if __name__=='__main__':repeat()
