"""Retain the full predeclared comparison sequence, including failed mechanisms."""
from pathlib import Path
import json
import numpy as np
from prove import RUNS,EVID,rows,rows_out,to_json,check,digest,read_vehicles
from windows import match

CASES=[('Pilot','long04','shadow05',0),('Dry east','dryT1','dryC1',0),('Dry west','westT1','westC1',1)]
def choose(pairs):
    passed=[x for x in pairs if x['result']=='passed']
    check(passed,'No verified exchange')
    return next((r for r in passed if r['weather']=='dry-v1'),passed[0])

def total(folder,audit):
    # Full-horizon counts are meaningful also when a request was cancelled or
    # a lane was still in use at the horizon. Avoid guessing its direction.
    for key in ('cars.bin','census.csv','strip.csv','actions.csv'):
        check(digest(folder/key)==audit['files'][key],'Historical data changed '+key)
    raw=read_vehicles(folder)
    c=list(rows(folder/'census.csv'))
    end=int(c[-1]['tick'])
    check([int(v['tick']) for v in c]==list(range(0,end+1,8)),'Broken census')
    after=raw['t']>0
    standing=raw['v100']<10
    segments=[int(r['segment']) for r in rows(folder/'strip.csv')]
    local=after&np.isin(raw['segment'],segments)
    result={}
    for name,include in [('city',after),('corridor',local)]:
        n=int(np.count_nonzero(include))
        wait=int(np.count_nonzero(include&standing))
        check(n>0,'Empty comparison')
        if name=='city':
            check(n==sum(int(r['vehicles']) for r in c[1:]) and wait==sum(int(r['stationary']) for r in c[1:]),
                  'Independent city totals disagree')
        result.update({name+'_samples':n,name+'_stopped':wait,name+'_pct':round(100*wait/n,5)})
    return result

def document():
    root=EVID/'street'
    all_counts=[];pairs=[]
    for label,trial,control,reverse in CASES:
        ac,co=RUNS/trial,RUNS/control
        setup=match(ac,co)
        evidence=root/(trial+'-'+control)
        config=[json.loads((root/n/'account.json').read_text()) for n in (trial,control)]
        check(config[1]['screen_result']=='control' and all(r['reverse']==reverse and r['completed'] and
              r['planned']==32768 and r['dry']==int(label!='Pilot') and r['signals']==r['gap']==1
              for r in config),'Incomplete or incorrect treatment schedule')
        check(config[0]['drain']==1 and config[1]['drain']==0,'Incorrect admission policy')
        check(setup['weather']==dict(rain=0,fog=0,cloud=0) or label=='Pilot','Unexpected weather difference')
        to_json(evidence/'setup.json',setup)
        arms=[]
        for name,role in ((control,'control'),(trial,'trial')):
            audit=json.loads((root/name/'audit.json').read_text())
            data=dict(pair=label,role=role,run=name,**total(RUNS/name,audit))
            arms.append(data);all_counts.append(data)
        left,right=arms
        changes={k+'_pp':round(right[k+'_pct']-left[k+'_pct'],5) for k in ('city','corridor')}
        status=config[0]['screen_result']
        if config[0]['restored'] and config[0]['return_probe']:
            diff=list(rows(evidence/'differences.csv'))
            proof=json.loads((root/trial/'verification.json').read_text())
            check(proof['mechanism_verified']==(status=='passed'),'Verification label changed')
            for filename in ('conditions.json','timing.json'):
                details=json.loads((evidence/filename).read_text())
                check(details['mechanism_verified']==proof['mechanism_verified'] and
                      details['diagnostic_only']==(status!='passed'),'Diagnostic result promoted')
            for k in ('city','corridor'):
                row,=[r for r in diff if r['phase']=='all' and r['zone']==k]
                check(abs(changes[k+'_pp']-float(row['difference_pp']))<1e-5,'Window check')
        else:check(status!='passed','No complete handback check')
        pairs.append(dict(label=label,trial=trial,control=control,result=status,
            weather='natural' if label=='Pilot' else 'dry-v1',loan_to='17368' if reverse else '24701',
            linked=config[0]['linked'],opened=config[0]['opened'],restored=config[0]['restored'],
            overlap_samples=config[0]['opposing_contact_ticks'],city_control=left['city_pct'],city_trial=right['city_pct'],
            corridor_control=left['corridor_pct'],corridor_trial=right['corridor_pct'],**changes))
    selected=choose(pairs)
    rows_out(root/'study.csv',pairs)
    rows_out(root/'study_counts.csv',all_counts)
    to_json(root/'selection.json',dict(trial=selected['trial'],control=selected['control'],
       scope='Scripted city corridor. Use the first passed dry pair, or the passed descriptive pilot.',
       criterion='Mechanism and completed observation only. No traffic outcome threshold.'))
    for r in pairs:print(r)
    return selected

if __name__=='__main__':document()
