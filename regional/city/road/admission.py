"""Test the narrow search gate, separately from the direction and occupancy checks."""
from collections import defaultdict
from itertools import groupby
from audit import rows,check

def evaluate(strip,probes,frames,checks,start,end,returned):
    keys=[(int(r['segment']),int(r['slot'])) for r in strip]
    corridor=[s for s,_ in keys]
    check(len(set(corridor))==len(keys)>=2,'Invalid drain scope')
    modes=defaultdict(list)
    for r in probes:
        selected=int(r['selected'])
        check(selected in (0,1) and int(r['tick'])==start,'Probe outside drain')
        a,b=(int(r['start']),int(r['first'])),(int(r['end']),int(r['last']))
        check(a[0]==corridor[0] and b[0]==corridor[-1] and (a in keys)==(b in keys)==bool(selected),'Probe endpoints')
        check(int(r['failed'])+int(r['ready'])==1 and r['ready'] in ('0','1'),'Unsettled probe')
        modes[selected].append(r)
    check(set(modes)=={0,1},'Need both probes')
    for mode,data in modes.items():
        head=data[0]
        check(all(all(v[k]==head[k] for k in ('first','last','ready','failed','denials')) for v in data),'Inconsistent probe')
        points=[(int(q['segment']),int(q['slot'])) for q in data]
        if head['ready']=='1':
            check(points[0]==(corridor[0],int(head['first'])) and points[-1]==(corridor[-1],int(head['last'])),'Probe route ends')
        else:check(points==[(0,0)],'Unexpected failed route')
        if mode:
            negative=head['failed']=='1' and int(head['denials'])>0
        else:
            # The pathfinder can report the starting offset and the end of
            # that lane. Collapse only consecutive equal lane positions, as
            # in the ordinary three route probes. Never hide a return visit.
            legs=[pair for pair,_ in groupby(points)]
            positive=head['ready']=='1' and [s for s,_ in legs]==corridor and not set(points).intersection(keys)
    seen=defaultdict(list)
    for r in frames:seen[int(r['tick'])].append(r)
    check(list(seen)==list(range(start,end+1,32)) and end>=start,'Missing admission sample')
    count=initial=int(modes[0][0]['denials'])
    check(count>=int(modes[1][0]['denials'])>=0,'Out-of-order probe counters')
    previous=None
    added=0
    for t,data in seen.items():
        snapshot=checks[t]
        check(int(snapshot['state'])==3 and all(r['state']=='3' for r in data),'Wrong drain state')
        expected=int(snapshot['reservations'])
        check(all(int(r['units'])==expected for r in data) and len(data)==max(1,expected),'Booking count')
        unique={int(r['unit']) for r in data}
        if expected:
            check(len(unique)==expected and min(unique)>0,'Duplicate booking')
            check(all((int(r['segment']),int(r['slot'])) in keys for r in data),'Outside loan')
        else:check(unique=={0},'Nonempty marker')
        current={tuple(int(r[k]) for k in ('unit','index','segment','slot','offset')) for r in data if int(r['unit'])}
        if previous is not None:added+=len(current-previous)
        else:first=len(current)
        previous=current
        denies,={int(r['denials']) for r in data}
        check(denies>=count,'Admission counter decreased')
        count=denies
    cleared=bool(returned and len(seen)>=2 and all(int(checks[t]['reservations'])==0 for t in (end-32,end)))
    return dict(requested=start,until=end,scans=len(seen),start_bookings=first,last_bookings=len(previous),
        added_or_changed_positions=added,negative_route=negative,parallel_route=positive,
        probe_rejections=initial,later_search_edges_rejected=count-initial,cleared=cleared,
        verified=negative and positive and not added and cleared)

def admission(folder):
    enabled=(folder/'drain.txt').exists()
    check(enabled or not any((folder/f).exists() for f in ('admission.csv','drain.csv')),'Undeclared admission gate')
    if not enabled:return None
    check((folder/'drain.txt').read_text().strip()=='no-new-approach' and
          all((folder/f).is_file() for f in ('gap.txt','separate.txt')) and not (folder/'shadow.txt').exists(),'Drain policy')
    events={r['action']:int(r['tick']) for r in rows(folder/'actions.csv')}
    if 'ASK_RETURN' not in events:
        check(not any((folder/f).exists() for f in ('admission.csv','drain.csv')),'Drain before request')
        return None
    checks={int(r['tick']):r for r in rows(folder/'checks.csv')}
    return evaluate(list(rows(folder/'strip.csv')),list(rows(folder/'admission.csv')),list(rows(folder/'drain.csv')),
        checks,events['ASK_RETURN'],events.get('RETURN_WITHDRAW',max(checks)),'RETURN_WITHDRAW' in events)
