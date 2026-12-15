"""Eligibility at the entrance to the assigned direction. Evaluation only.

For a control we ask which sampled approaches *would* have a direct link in
the paired trial graph. These are bounds on observed opportunities, not
estimates of path choice had the road changed.
"""
import json
from collections import Counter,defaultdict
import numpy as np
from prove import EVID,RUNS,rows,rows_out,check,digest,read_vehicles,to_json
from study import CASES

def edge_at_entry(track,entry,first,inlets,window=448):
    # The engine may lead physical movement when switching the target lane.
    # Require two adjacent samples to show movement across this node.
    for j in range(len(track)-1,0,-1):
        t,s,lane=track[j]
        before,arm,source=track[j-1]
        if t>entry:continue
        if before<entry-window:break
        if t-before==8 and s==first and lane and (arm,source) in inlets:
            return before,arm,source,t,lane
    return None

def sources(run,trial,passages,start,stop):
    path=RUNS/run;active=RUNS/trial
    first,gate=[int(v.split()[0]) for v in (active/'street.txt').read_text().splitlines()[:2]]
    for a,keys in [(path,['cars.bin','lanes.csv','life.csv']),(active,['turns-borrowed.csv','lanes-borrowed.csv','strip.csv'])]:
        files=json.loads((EVID/'street'/a.name/'audit.json').read_text())['files']
        for k in keys:check(digest(a/k)==files[k],'Changed inlet evidence '+k)
    strip=list(rows(active/'strip.csv'))
    check(first==int(strip[0]['segment']),'Mismatched occupied arm')
    loan=int(strip[0]['lane_id'])
    ids={(int(r['segment']),int(r['slot'])):int(r['id']) for r in rows(path/'lanes.csv')}
    active_ids={(int(r['segment']),int(r['slot'])):int(r['id']) for r in rows(active/'lanes-borrowed.csv')}
    check(ids==active_ids,'Lane identities differ')
    approaches={(int(r['segment']),int(r['id'])) for r in rows(active/'lanes-borrowed.csv')
                if int(r['b'])==gate and int(r['segment'])!=first}
    moves={(int(r['lane']),int(r['target'])):r['type'] for r in rows(active/'turns-borrowed.csv') if int(r['node'])==gate}
    focus=[r for r in passages if r['run']==run and int(r['pad'])==24 and r['direction']=='priority'
           and start<float(r['entry_tick'])<=stop]
    cars=read_vehicles(path)
    life={int(r['identity']):int(r['tick']) for r in rows(path/'life.csv') if r['kind']=='enter'}
    chosen=cars[np.isin(cars['identity'],[int(r['identity']) for r in focus])]
    seen=defaultdict(list)
    for r in chosen:
        seg=int(r['segment'])
        lane=ids.get((seg,int(r['slot'])),0)
        seen[int(r['identity'])].append((int(r['t']),seg,lane))
    cases=[]
    for p in focus:
        k=int(p['identity'])
        t=float(p['entry_tick'])
        start_step=life[k]
        found=edge_at_entry(seen[k],t,first,approaches)
        before,arm,source,at,lane=found if found else (None,)*5
        category=moves.get((source,loan),'none') if found else 'unresolved'
        cases.append(dict(trial=trial,run=run,identity=k,entry=t,entered_game=start_step,
           first_seen_after_open=int(start_step>start),source_tick=before,approach=arm,from_lane=source,
           arrival_tick=at,to_lane=lane,loan=loan,candidate_link=category,
           transition_after_open=int(at>start) if found else None,used_slot=int(lane==loan) if found else None))
    return cases

def describe(items,run,trial):
    links=[r for r in items if r['candidate_link'] not in ('none','unresolved')]
    unlinked=[r for r in items if r['candidate_link']=='none']
    unknown=sum(r['candidate_link']=='unresolved' for r in items)
    check(len(links)+len(unlinked)+unknown==len(items),'Inlet partition')
    return dict(trial=trial,arm=run,kind='observed' if trial==run else 'apply_trial_graph_to_control',
        entries=len(items),direct=len(links),no_direct=len(unlinked),unresolved=unknown,
        edge_after_open=sum(r['transition_after_open']==1 for r in links),
        new_and_direct=sum(r['first_seen_after_open'] for r in links),
        entered_on_loan_slot=sum(r['used_slot']==1 for r in items) if run==trial else None)

def build():
    table=[];details=[]
    root=EVID/'street'
    for _,trial,control,_ in CASES:
        config=json.loads((root/trial/'account.json').read_text())
        if not config['restored']:continue
        joined=root/(trial+'-'+control)
        passages=list(rows(joined/'passages.csv'))
        for run in (control,trial):
            items=sources(run,trial,passages,config['opened'],config['return_withdrawn'])
            record=describe(items,run,trial)
            count,=[v for v in rows(joined/'travel.csv') if v['run']==run and v['pad']=='24' and
                   v['phase']=='loan' and v['direction']=='priority']
            check(int(count['entries'])==record['entries'],'Entry denominator')
            print(record)
            table.append(record);details.extend(items)
    rows_out(root/'entrance.csv',table);rows_out(root/'entrance_details.csv',details)
    to_json(root/'entrance_method.json',dict(approach_search_ticks=448,step=8,gate_inset_m=24,
        scope='Assigned lane transitions in two consecutive samples. Clock based on entry past the first internal line.',
        limits='Uses a frozen turn snapshot from 128 ticks after opening. A direct edge does not guarantee use. A vehicle can have a path before it is first observed.'))
if __name__=='__main__':build()
