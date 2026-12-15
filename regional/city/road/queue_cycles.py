"""Offline red and green exposure at the westbound exit of the study road."""
from collections import defaultdict
import json
import numpy as np
from windows import assignments,periods,validate_phases,rows,rows_out,check,digest,RUNS,EVID

NODE=17368
ARM=35778
STEP=8

def green_windows(signals,stop):
    observed={k:signals[k] for k in signals if k%STEP==0}
    check(set(observed)==set(range(256,stop+1,STEP)) and all(v in (0,1) for v in observed.values()),'Signal coverage')
    start=None;result=[]
    for t in sorted(observed):
        if observed[t]==1 and start is None:start=t
        if observed[t]==0 and start is not None:
            check(t-start==320,'Unexpected duration of green')
            result.append((start,t))
            start=None
    check(all(v-u==1504 for (u,_),(v,_) in zip(result,result[1:])),'Signal cycle change')
    return result

def at_release(snapshots,open_t,close_t):
    first=snapshots.get(open_t,set())
    last=snapshots.get(close_t,set())
    persistent=set(first)
    for t in range(open_t+STEP,close_t+1,STEP):persistent.intersection_update(snapshots.get(t,set()))
    return dict(t_open=open_t,t_close=close_t,before=len(first),end=len(last),also_at_end=len(first&last),
         held_throughout=len(persistent),new_at_end=len(last-first),
         any_empty=int(any(not snapshots.get(t) for t in range(open_t+STEP,close_t+1,STEP))))

def positions(vehicles,start,end,keys,pos,unit):
    # Track only initially waiting lifetimes. The follow-up uses all street
    # assignments, including changed paths and vehicles with no current lane.
    lo,hi=np.searchsorted(vehicles['t'],(start,end+1))
    data=vehicles[lo:hi]
    if not keys:return []
    found=data[np.isin(data['identity'],list(keys))]
    raw=np.column_stack((found['x10'],found['z10']))/10-pos
    along=raw@unit
    lateral=raw@np.array([unit[1],-unit[0]])
    output=[]
    for key in sorted(keys):
        idx=np.flatnonzero(found['identity']==key)
        trajectory=found[idx]
        check(len(idx)>0 and trajectory[0]['t']==start and int(trajectory[0]['v100'])<10,
              'Missing waiting observation')
        complete=np.array_equal(trajectory['t'],np.arange(start,end+1,STEP))
        j=idx[-1]
        a=along[j];b=lateral[j]
        if not complete:outcome='unknown'
        elif a<0 or abs(b)>9:outcome='beyond'
        elif a>=60:outcome='upstream'
        elif int(trajectory[-1]['v100'])<10:outcome='still'
        else:outcome='moving_inside'
        output.append(dict(identity=key,observed=len(idx),first_m=round(along[idx[0]],3),
                    final_m=round(a,3),final_offset=round(b,3),last_tick=int(trajectory[-1]['t']),
                    final_speed_100=int(trajectory[-1]['v100']),outcome=outcome))
    return output

def sample(folder,treated,trial,spans):
    audit=json.loads((EVID/'street'/folder.name/'audit.json').read_text())
    keys=['junctions.csv','cars.bin','lanes.csv','nodes.csv','street.txt']
    if treated:keys.append('lanes-borrowed.csv')
    for k in keys:check(digest(folder/k)==audit['files'][k],'Raw file mismatch '+k)
    validate_phases(folder)
    stop=spans[-1][2]
    check(stop==audit['end'],'Signal clock end')
    signals={int(r['tick']):int(r['vehicles']) for r in rows(folder/'junctions.csv')
             if int(r['node'])==NODE and int(r['arm'])==ARM}
    windows=green_windows(signals,stop)
    nodes={int(r['node']):np.array([float(r['x']),float(r['z'])]) for r in rows(folder/'nodes.csv')}
    pos=nodes[NODE]
    back=nodes[9519]-pos
    unit=back/np.linalg.norm(back)
    vehicles,census,local,branches,labels=assignments(folder,spans,treated)
    west=1 if (folder/'reverse.txt').exists() else -1
    near=local[(local['segment']==ARM)&(labels==west)&(local['t']>256)]
    coords=np.column_stack((near['x10'],near['z10']))/10-pos
    along=coords@unit
    lateral=coords@np.array([unit[1],-unit[0]])
    selected=near[(along>=0)&(along<60)&(abs(lateral)<=9)]
    snapshots=defaultdict(set)
    all_cars=defaultdict(set)
    for r in selected:
        t=int(r['t']);key=int(r['identity'])
        check(t%8==0 and key not in all_cars[t],'Duplicate body')
        all_cars[t].add(key)
        if r['v100']<10:snapshots[t].add(key)
    keys=dict(trial=trial,run=folder.name,treated=int(treated))
    cycle=[];lives=[]
    for start,end in windows:
        phase=next((phase for phase,lo,hi in spans[:-1] if lo<start and end<=hi),'boundary')
        entry=at_release(snapshots,start,end)
        follow=positions(vehicles,start,end,snapshots.get(start,set()),pos,unit)
        counts={label:sum(p['outcome']==label for p in follow) for label in
                ('beyond','upstream','still','moving_inside','unknown')}
        check(sum(counts.values())==entry['before'],'Discharge count')
        lives.extend(dict(**keys,t_open=start,t_close=end,**obs) for obs in follow)
        cycle.append(dict(**keys,phase=phase,**entry,**counts))
    # At an exact phase edge, classify the preceding 8-tick interval.
    # This is a timing diagnostic, not an attribution of stopping to red.
    output=[]
    for phase,lo,hi in (spans[2],spans[-1]):
        subset=cycle if phase=='all' else [r for r in cycle if r['phase']==phase]
        times=range(max(lo,256)+STEP,hi+1,STEP)
        phases={}
        for value,colour in [(1,'green'),(0,'red')]:
            stamp=[t for t in times if signals[t-STEP]==value]
            phases[colour+'_polls']=len(stamp)
            phases[colour+'_cars']=sum(len(all_cars[t]) for t in stamp)
            phases[colour+'_near']=sum(len(snapshots[t]) for t in stamp)
        q=sum(phases[tag+'_near'] for tag in ('red','green'))
        output.append(dict(**keys,phase=phase,**phases,red_fraction_pct=round(phases['red_near']*100/q,3) if q else None,
            cycles=len(subset),nonempty=sum(r['before']>0 for r in subset),empty_end=sum(r['end']==0 for r in subset),
            cleared=sum(r['before']>0 and r['end']==0 for r in subset),
            near_before=sum(r['before'] for r in subset),also_at_end=sum(r['also_at_end'] for r in subset),
            held_throughout=sum(r['held_throughout'] for r in subset),peak_start=max((r['before'] for r in subset),default=None)))
    return cycle,output,lives

def main():
    folder=EVID/'street'
    cycles=[];summary=[];follow=[]
    for row in rows(folder/'study.csv'):
        trial=row['trial']
        spans=periods(json.loads((folder/trial/'verification.json').read_text())['guard'])
        for treatment,name in ((False,row['control']),(True,trial)):
            c,s,w=sample(RUNS/name,treatment,trial,spans)
            cycles+=c;summary+=s;follow+=w
            print(name,*(s[-1][k] for k in ('nonempty','cleared','near_before','also_at_end','held_throughout','red_fraction_pct')),flush=True)
    rows_out(folder/'green_cycles.csv',cycles)
    rows_out(folder/'exit_queue.csv',summary)
    rows_out(folder/'exit_positions.csv',follow)
    from collections import Counter
    print(Counter(r['outcome'] for r in follow))

if __name__=='__main__':main()
