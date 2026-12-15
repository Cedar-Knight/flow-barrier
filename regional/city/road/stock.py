"""Independent parked-vehicle retention at each observed road transition."""
from collections import defaultdict
from math import dist,isfinite
from audit import rows,check,write_csv,to_json

def evaluate(actions,entries):
    events={int(e['tick']):e for e in actions if e['old']!=e['new']}
    snapshots=defaultdict(dict)
    closed=set()
    for r in entries:
        delay=int(r['offset'])
        start=int(r['tick'])-delay
        key=start,delay
        check(start in events and delay in (0,1,32) and key not in closed,'Unexpected parking check')
        event=events[start]
        check(int(r['state'])==int(event['old' if not delay else 'new']),'Parking check in wrong state')
        slot=int(r['id'])
        if slot==0:
            check(len(snapshots[key])==int(r['count']),'Parking coverage')
            closed.add(key)
            continue
        ident=slot,int(r['model']),int(r['owner'])
        x,y,z=(float(r[k]) for k in ('x','y','z'))
        check(slot>0 and slot not in snapshots[key] and int(r['count'])==0 and
              all(isfinite(v) for v in (x,y,z)) and -762<=x<=-388 and 281<=y<=291 and -342<=z<=-298,
              'Invalid parking sample')
        snapshots[key][slot]=(ident,(x,y,z))
    check(closed=={(t,k) for t in events for k in (0,1,32)},'Missing parked-vehicle snapshot')
    original=lost=moved=added=0
    records=[]
    for start,e in events.items():
        before=snapshots[start,0]
        baseline=dict(before.values())
        original+=len(baseline)
        for delay in (1,32):
            now=dict(snapshots[start,delay].values())
            absent=baseline.keys()-now.keys()
            new=now.keys()-baseline.keys()
            common=baseline.keys()&now.keys()
            shifts=[dist(baseline[k],now[k]) for k in common]
            changed=sum(v>.10 for v in shifts)
            if delay==1:
                lost+=len(absent);moved+=changed;added+=len(new)
            records.append(dict(tick=start,event=e['action'],offset=delay,initial=len(baseline),current=len(now),
                retained=len(common),lost=len(absent),new=len(new),moved_10cm=changed,max_shift_m=round(max(shifts,default=0),5)))
    result=dict(changes=len(events),baseline_observations=original,lost_next_tick=lost,added_next_tick=added,
                moved_next_tick=moved,verified=bool(original and len(events)==6 and not(lost or moved)))
    return result,records

def review(folder,out):
    opt=folder/'refresh.txt'
    if not opt.exists():
        check(not (folder/'street-stock.csv').exists(),'Parking census option missing')
        return None
    check(opt.read_text().strip()=='lanes-v1','Unknown update option')
    data=list(rows(folder/'street-stock.csv'))
    answer,roll=evaluate(rows(folder/'actions.csv'),data)
    if data:
        write_csv(out/'parked_slots.csv',list(data[0]),(r.values() for r in data))
        write_csv(out/'parked_changes.csv',list(roll[0]),(r.values() for r in roll))
    to_json(out/'parking.json',answer)
    return answer
