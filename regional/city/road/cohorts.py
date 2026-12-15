"""How much of the observed traffic was already in the game at opening?

An observed lifetime can outlive or change its current path unit. This measures
exposure to a road change, never the exact time at which a path was planned.
"""
import json
import statistics
from prove import RUNS,EVID,rows,rows_out,check,digest,to_json
from study import CASES

def summarise(folder,passages,start,end):
    start=int(start);end=int(end)
    check(0<start<end,'Invalid admission window')
    life={}
    for r in rows(folder/'life.csv'):
        if r['kind']!='enter':continue
        k=int(r['identity'])
        check(k not in life,'Recycled observed lifetime')
        life[k]=r
    items=[]
    for r in passages:
        if r['run']!=folder.name or int(r['pad'])!=24:continue
        tick=float(r['entry_tick'])
        if not start<tick<=end:continue
        v=life[int(r['identity'])]
        check(int(v['tick'])<=tick and int(v['id'])==int(r['vehicle']),'Broken crossing cohort')
        items.append(dict(run=folder.name,identity=int(r['identity']),vehicle=int(v['id']),
            direction=r['direction'],model=int(v['model']),first_seen=int(v['tick']),
            first_seen_after_open=int(v['tick'])>start,entry=tick,observed_age=round(tick-int(v['tick']),3),
            confirmed=int(r['status']=='passed')))
    return items

def produce():
    root=EVID/'street'
    ledger=[];reports=[]
    for label,trial,control,_ in CASES:
        joint=root/(trial+'-'+control)
        account=json.loads((root/trial/'account.json').read_text())
        if not account['restored']:continue
        begin=account['opened']
        end=account['return_requested']
        close=account['return_withdrawn']
        check(begin<end<=close,'Invalid transfer order')
        passage=list(rows(joint/'passages.csv'))
        for arm in (control,trial):
            expected=json.loads((root/arm/'audit.json').read_text())['files']
            check(digest(RUNS/arm/'life.csv')==expected['life.csv'],'Changed exposure source')
            items=summarise(RUNS/arm,passage,begin,close)
            ledger.extend(items)
            for direction in ('priority','opposite'):
                data=[r for r in items if r['direction']==direction]
                travel,=[r for r in rows(joint/'travel.csv') if r['run']==arm and r['pad']=='24'
                    and r['phase']=='loan' and r['direction']==direction]
                check(len(data)==int(travel['entries']) and sum(r['confirmed'] for r in data)==int(travel['completed']),
                      'Unbalanced exposure')
                old=sum(not r['first_seen_after_open'] for r in data)
                reports.append(dict(pair=label,arm=arm,direction=direction,opened=begin,stop_booking=end,
                    withdrawn=close,entries=len(data),unique=len({r['identity'] for r in data}),
                    known_at_opening=old,appeared_later=len(data)-old,
                    during_drain=sum(r['entry']>end for r in data),
                    median_observed_age=round(statistics.median(r['observed_age'] for r in data),2) if data else None))
    rows_out(root/'entry_cohorts.csv',reports)
    rows_out(root/'entry_ages.csv',ledger)
    to_json(root/'exposure.json',dict(unit='Observed lifetime in ticks',main_inset_m=24,
        window='Entry after opening, up to and including actual withdrawal. Same ticks in each arm.',
        limit='A lifetime can change routes. Age does not identify path creation or eligibility for a lane.'))
    for r in reports:
        print(r['arm'],r['direction'],r['entries'],r['known_at_opening'],r['appeared_later'],r['during_drain'])
if __name__=='__main__':produce()
