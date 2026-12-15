"""Audit of a temporary filter on walk-to-drive search steps."""
from audit import check,rows,write_csv

def verify(records,stopped,changes,links,lanes,both=False):
    stages=[(32,0)]+changes
    def lane(r):
        return tuple(int(r[k]) for k in ('ok','to','lane'))
    seen=0
    blocked=0
    baseline={}
    tests=0
    for t,state in stages:
        for seg in links:
            for direction in (0,1,4,5):
                check(seen<len(records),'Short access readback')
                r=records[seen]
                seen+=1
                check((t,state,seg,direction)==tuple(int(r[k]) for k in ('tick','state','segment','from')),
                      'Out-of-order access readback')
                count=int(r['blocked'])
                check(blocked<=count and (t>32 or count==0),'Unexpected curb rejection counter')
                blocked=count
                key=seg,direction
                if t==32:
                    expected={0:4,1:5,4:0,5:1}[direction]
                    ok,index,slot=lane(r)
                    check(ok==1 and index==expected and slot>0,'Unexpected original sidewalk access')
                    if direction<2:check(slot==lanes[seg,index],'Wrong car lane')
                    baseline[key]=lane(r)
                gate=state!=0 and direction==1
                tests+=int(gate)
                check(int(r['tests'])==tests,'Incorrect probe counter')
                target=(0,-1,0) if gate or (both and state!=0 and direction==5) else baseline[key]
                check(lane(r)==target,'Changed an unrelated curb or left the arrival link open')
    check(seen==len(records) and len(stopped)==1,'Unaccounted curb tests')
    official,synthetic=[int(stopped[0][k]) for k in ('blocked','tests')]
    tests=len(links)*sum(s!=0 for _,s in stages)
    check(official==blocked and synthetic==tests and int(records[-1]['tests'])==tests,'Arrival rejection mismatch')
    return dict(probes=seen,denied_probes=tests,rejected_search_steps=official,
                released=True,restored=stages[-1][1]==0,verified=stages[-1][1]==0 and official>0)

def departure(records,exits,stopped):
    expected=[r for r in records if int(r['from'])==5]
    check(len(expected)==len(exits) and len(stopped)==1 and len(exits)>0,'Incorrect departure length')
    blocked=tests=0
    for ref,r in zip(expected,exits):
        for k in ('tick','state','segment','ok','to','lane'):
            check(int(r[k])==int(ref[k]),'Departure and curb probes disagree')
        active=int(r['state'])!=0
        tests+=int(active)
        count=int(r['blocked'])
        check(int(r['tests'])==tests and count>=blocked and (int(r['tick'])>32 or count==0),
              'Invalid departure counter')
        blocked=count
    check(int(stopped[0]['tests'])==tests and int(stopped[0]['blocked'])==blocked,
          'Departure counters changed after release')
    restored=int(exits[-1]['state'])==0
    return dict(probes=len(exits),denied_probes=tests,rejected_search_steps=blocked,
                released=True,restored=restored,verified=restored and tests>0 and blocked>0)


def review(folder,out,links):
    both=(folder/'departures.txt').exists()
    if both:
        check((folder/'departures.txt').read_text().strip()=='walk-out-v1' and
              (folder/'rail.txt').read_text().strip()=='bow-v4' and (folder/'arrivals.txt').exists(),
              'Departure test requires the bent rail and arrival checks')
    else:
        check(not (folder/'departures.csv').exists() and not (folder/'departures-stopped.csv').exists(),
              'Undeclared departure test')
    if not (folder/'arrivals.txt').exists():
        check(not (folder/'arrivals.csv').exists(),'Undeclared curb access test')
        return None
    check((folder/'arrivals.txt').read_text().strip()=='walk-in-v1' and (folder/'channel.txt').is_file()
          and not (folder/'curb-freeze.txt').exists(),'Unexpected arrival policy')
    lanes={(int(r['segment']),int(r['slot'])):int(r['id']) for r in rows(folder/'lanes.csv')
           if int(r['segment']) in links}
    changes=[(int(r['tick']),int(r['new'])) for r in rows(folder/'actions.csv') if r['new']!=r['old']]
    records=list(rows(folder/'arrivals.csv'))
    info=verify(records,list(rows(folder/'arrivals-stopped.csv')),changes,links,lanes,both)
    if both:
        exits=list(rows(folder/'departures.csv'))
        info['departure']=departure(records,exits,list(rows(folder/'departures-stopped.csv')))
        info['verified']=info['verified'] and info['departure']['verified']
        write_csv(out/'departures.csv',list(exits[0]),(r.values() for r in exits))
        for label in ('arrivals','departures'):
            end=list(rows(folder/(label+'-stopped.csv')))
            write_csv(out/(label+'-stopped.csv'),list(end[0]),(r.values() for r in end))
    write_csv(out/'arrivals.csv',list(records[0]),(r.values() for r in records))
    return info
