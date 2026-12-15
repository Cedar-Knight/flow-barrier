"""Count the overlap of path vetoes, vehicle presence and missing clearance."""
from collections import Counter,defaultdict
import gzip
import json
from prove import RUNS,EVID,rows,rows_out,check,digest

def classify(r):
    # Exclusive groups for the main lane scan. Swept-area checks on the
    # segmented rail are additional, independent vetoes outside this table.
    if int(r['available'])==0:return 'signal'
    if int(r['pending']) or int(r['unknown']):return 'unresolved'
    body=any(int(r[k])>0 for k in ('physical','current','parked'))
    held=int(r['reservations'])>0
    if held:return 'path_and_body' if body else 'path_only'
    return 'body_only' if body else 'clear_at_poll'

def study(name):
    path=RUNS/name
    folder=EVID/'street'/name
    audit=json.loads((folder/'audit.json').read_text())
    for leaf in ('checks.csv','actions.csv','owners.csv'):
        check(audit['files'][leaf]==digest(path/leaf),'Unmatched clearance source')
    times={r['action']:int(r['tick']) for r in rows(path/'actions.csv')}
    start=times['WITHDRAW'];opening=times['OPEN']
    holders={int(r['tick']):r for r in rows(folder/'holders.csv')}
    # Keep the small native file verbatim so an offline check can associate
    # multiple units with one owner without using the original simulation.
    raw=path/'owners.csv'
    (folder/'owners.csv.gz').write_bytes(gzip.compress(raw.read_bytes(),compresslevel=6,mtime=0))
    census=defaultdict(list)
    for r in rows(raw):census[int(r['tick'])].append(r)
    data=[]
    solo=[]
    for r in rows(path/'checks.csv'):
        t=int(r['tick'])
        if not start<t<=opening:continue
        holder=holders.get(t)
        expected=t%256==0
        check((holder is not None)==expected,'Owner sampling interval')
        services=None
        only=None
        distance=None
        if expected:
            count=int(holder['vehicle_slots'])
            services=int(holder['service_lifetimes'])
            pool=census.get(t,[])
            units={item['unit'] for item in pool}
            ids={item['id'] for item in pool if item['type']=='vehicle'}
            check(len(units)==int(holder['path_units'])==int(r['reservations']) and len(ids)==count,
                  'Reservation count')
            if len(units)>1 and len(ids)==1 and all(q['type']=='vehicle' for q in pool):
                only=int(next(iter(ids)))
                dist={float(q['distance']) for q in pool}
                check(len(dist)==1,'Inconsistent owner distance')
                distance=next(iter(dist))
                solo.append((t,distance))
        data.append(dict(run=name,tick=t,kind=classify(r),
            **{k:int(r[k]) for k in ('available','pending','unknown','reservations','physical','parked','current')},
            vehicles=count if expected else None,services=services,single_holder=only,midpoint_m=distance))
    check([r['tick'] for r in data]==list(range(start+32,opening+1,32)),'Incomplete readiness history')
    subtotal=Counter(r['kind'] for r in data)
    service=[r for r in data if r['services'] is not None and r['reservations']]
    summary=dict(run=name,withdraw=start,opening=opening,delta=opening-start,scans=len(data),**{k:subtotal[k]
        for k in ('signal','unresolved','path_only','path_and_body','body_only','clear_at_poll')},
        path_only_pct=round(subtotal['path_only']*100/len(data),4),
        owner_polls_with_routes=len(service),with_service=sum(r['services']>0 for r in service),
        multiple_units_one_vehicle=len(solo),farthest_single_m=max((x[1] for x in solo),default=None),
        last_route=max((r['tick'] for r in data if r['reservations']),default=None))
    return summary,data

def main():
    dest=EVID/'street'
    grades=[];polls=[]
    for row in rows(dest/'exchange_times.csv'):
        n=row['run']
        if not row['open'] or not (dest/n/'verification.json').exists():continue
        summary,samples=study(n)
        grades.append(summary);polls.extend(samples)
        print(n,summary['path_only'],summary['scans'],summary['with_service'],summary['owner_polls_with_routes'])
    rows_out(dest/'wait_causes.csv',grades)
    rows_out(dest/'wait_checks.csv',polls)

if __name__=='__main__':main()
