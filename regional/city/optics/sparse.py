"""Matched-window, held-out ablation of one fixed, five-view camera array."""
import argparse
from collections import Counter
from fractions import Fraction
import itertools
import json
from pathlib import Path
from statistics import fmean
from metrics import RUNS,EVID,rows,save,to_json,digest,check,analyse
from score import reference,read_vehicles,pressure
from advise import mean_vote,decisions

SOURCE=Path(__file__).resolve().parent
ROOT=EVID/'eyes'/'sparse'
SLOTS=(0,1,2,3,4)
LINKS=(35778,2739,16012,5620,35006)
TRUTH=(0,1,3,4)
ALL=tuple(s for n in range(1,6) for s in itertools.combinations(SLOTS,n))
LABELS=(-1,0,1)
TRAIN='rank01'
TEST='rank02'

def name(s):
    return ' '.join(map(str,s))

def compare(observed,estimated):
    check(len(observed)==len(estimated)>0 and all(x in LABELS for x in observed) and
          all(x is None or x in LABELS for x in estimated),'Empty or invalid labels')
    support=Counter(observed)
    joint=Counter(zip(observed,estimated))
    balanced=sum(Fraction(joint[c,c],n) for c,n in support.items())/len(support)
    neutral=support[0]
    active=len(observed)-neutral
    unavailable=joint[-1,None]+joint[1,None]
    reverse=joint[-1,1]+joint[1,-1]
    correct=joint[-1,-1]+joint[1,1]
    misses=joint[-1,0]+joint[1,0]
    false=joint[0,-1]+joint[0,1]
    check(active==unavailable+reverse+correct+misses and neutral==joint[0,0]+false+joint[0,None],
          'Incorrect decision accounting')
    return dict(windows=len(observed),classes=len(support),towards_signal=support[1],away=support[-1],
        neutral=neutral,active=active,correct_active=correct,reverse=reverse,neutral_miss=misses,
        no_reading_active=unavailable,correct_neutral=joint[0,0],false_action=false,no_reading_neutral=joint[0,None],
        agreement=correct+joint[0,0],missing=unavailable+joint[0,None],
        agreement_pct=round((correct+joint[0,0])*100/len(observed),4),balanced_pct=round(float(100*balanced),4),
        exact=str(balanced))

def pick(table):
    def key(s):
        row=table[s]
        return -Fraction(row['exact']),row['reverse'],row['false_action'],len(s),s
    return {str(k):list(min((s for s in table if not k or len(s)==k),key=key)) for k in range(6)}

def load_fixed(path,ticks):
    blocks,sites,meta=analyse(path)
    check(len(blocks)==1 and len(sites)==5,'Single array required')
    files={'optics.txt':['5',str(ticks),'2','8','560'],'capture.txt':['40'],'tracker.txt':['Persistent'],
           'layout.txt':['Corridor'],'lab.txt':['Camera','1','Graphics']}
    for leaf,lines in files.items():
        check((path/leaf).read_text(encoding='utf-8-sig').splitlines()==lines,'Unplanned camera input '+leaf)
    poses=list(rows(path/'poses.csv'))
    check(tuple(int(p['segment']) for p in poses)==LINKS and all(
        float(p['dx'])<-.99 and abs(float(p['dz']))<.01 for p in poses),'Layout or heading changed')
    check(meta['end']==ticks and blocks[0]['locations']==5,'Incomplete study')
    spec={k:meta['files'][k] for k in ('poses.csv','lens.txt','workers.txt','range.txt','device.txt')}
    spec['worker.json']=digest(path/'worker.json')
    for code in ('plan.md','advise.py','sparse.py','score.py','../../vision/window.py'):
        spec[code]=digest(SOURCE/code)
    audit={k:meta['files'][k] for k in ('optical.csv','fresh.csv','exposures.csv','cars.bin','cost.csv','versions.csv')}
    return poses,spec,audit

def trial(path,start,end,trained=None):
    poses,settings,audit=load_fixed(path,end)
    if trained:
        check(settings==trained['settings'] and trained['run']!=path.name,'Changed camera worker or settings')
    polls=list(range(start+384,end+1,128))
    check(len(polls)==94,'Prospective sample size')
    # Estimate all image votes before opening the planar data for scoring.
    data=dict(decisions(rows(path/'optical.csv'),SLOTS,polls))
    estimates={s:[mean_vote([data[t][i] for i in s]) for t in polls] for s in ALL}
    sensor_rows=[]
    for t in polls:
        for i in SLOTS:
            p=data[t][i]
            sensor_rows.append(dict(end=t,site=i,available=int(p is not None),
                pressure_f=None if not p else p[0],pressure_b=None if not p else p[1]))
    save(ROOT,path.name+'_rgb.csv',sensor_rows)

    subjects=read_vehicles(path)
    marks={t:{} for t in polls}
    reference_rows=[]
    for i in TRUTH:
        counts,events=reference(subjects,poses[i],end)
        for t in polls:
            frame=counts[(t-128)//8:t//8]
            item=[]
            for side in range(2):
                stock,stopped=frame[:,side].mean(axis=0)
                flow=sum(t-128<u<=t for u in events[side])
                item.append(float(pressure(2*flow,stock,stopped)))
            marks[t][i]=item
            reference_rows.append(dict(end=t,site=i,pressure_f=item[0],pressure_b=item[1]))
    save(ROOT,path.name+'_reference.csv',reference_rows)
    actual=[mean_vote([marks[t][i] for i in TRUTH]) for t in polls]
    table={s:compare(actual,estimates[s]) for s in ALL}
    if trained is None:chosen=pick(table)
    else:chosen=trained['selected']
    check(set(chosen)==set(str(k) for k in range(6)) and all(
        tuple(s) in ALL and (k=='0' or len(s)==int(k)) for k,s in chosen.items()),'Invalid selection')

    stats=[dict(budget=len(s),slots=name(s),segments=name([LINKS[i] for i in s]),
             within_budget=int(list(s)==chosen[str(len(s))]),selected=int(list(s)==chosen['0']),
             ends=int(s==(0,1)),**table[s]) for s in ALL]
    save(ROOT,path.name+'_scores.csv',stats)
    save(ROOT,path.name+'_votes.csv',[dict(end=t,ref=actual[j],**{'slots_'+''.join(map(str,s)):estimates[s][j] for s in ALL})
        for j,t in enumerate(polls)])
    uniform=[]
    for k in range(1,6):
        subset=[r for r in stats if r['budget']==k]
        record=next(r for r in subset if r['within_budget'])
        keys=('agreement_pct','balanced_pct','reverse','false_action','missing','correct_active')
        average={'random_'+field:round(fmean(r[field] for r in subset),4) for field in keys}
        uniform.append(dict(budget=k,placements=len(subset),slots=record['slots'],selected=record['selected'],
            **{field:record[field] for field in keys},**average))
    save(ROOT,path.name+'_budgets.csv',uniform)
    print(path.name,chosen)
    for r in stats:
        if r['within_budget'] or r['ends']:print(r['slots'],r['balanced_pct'],r['correct_active'],r['active'],r['reverse'],r['false_action'],r['missing'])
    return dict(run=path.name,begin_exclusive=start,end=end,opportunities=len(polls),settings=settings,
        audit=audit,selected=chosen,counts={str(x):actual.count(x) for x in LABELS},
        scores=digest(ROOT/(path.name+'_scores.csv')),rgb=digest(ROOT/(path.name+'_rgb.csv')),
        reference=digest(ROOT/(path.name+'_reference.csv')),votes=digest(ROOT/(path.name+'_votes.csv')),
        budgets=digest(ROOT/(path.name+'_budgets.csv')))

def run(mode):
    file=ROOT/'frozen.json'
    if mode=='fit':
        rec=trial(RUNS/TRAIN,0,12288)
        if file.exists():check(json.loads(file.read_text())==rec,'Frozen rank changed')
        else:to_json(file,rec)
    else:
        frozen=json.loads(file.read_text())
        check(frozen['run']==TRAIN and frozen['scores']==digest(ROOT/(TRAIN+'_scores.csv')),'Changed rank data')
        result=trial(RUNS/TEST,12288,24576,frozen)
        result['trained_on']=TRAIN
        result['frozen']=digest(file)
        to_json(ROOT/'holdout.json',result)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('mode',choices=('fit','test'))
    run(cli.parse_args().mode)
