"""Audit of a temporary filter on walk-to-drive search steps."""
from audit import check,rows,write_csv

def verify(records,stopped,changes,links,lanes):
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
                target=(0,-1,0) if gate else baseline[key]
                check(lane(r)==target,'Changed an unrelated curb or left the arrival link open')
    check(seen==len(records) and len(stopped)==1,'Unaccounted curb tests')
    official,synthetic=[int(stopped[0][k]) for k in ('blocked','tests')]
    tests=len(links)*sum(s!=0 for _,s in stages)
    check(official==blocked and synthetic==tests and int(records[-1]['tests'])==tests,'Arrival rejection mismatch')
    return dict(probes=seen,denied_probes=tests,rejected_search_steps=official,
                released=True,restored=stages[-1][1]==0,verified=stages[-1][1]==0 and official>0)

def review(folder,out,links):
    if not (folder/'arrivals.txt').exists():
        check(not (folder/'arrivals.csv').exists(),'Undeclared curb access test')
        return None
    check((folder/'arrivals.txt').read_text().strip()=='walk-in-v1' and (folder/'channel.txt').is_file()
          and not (folder/'curb-freeze.txt').exists(),'Unexpected arrival policy')
    lanes={(int(r['segment']),int(r['slot'])):int(r['id']) for r in rows(folder/'lanes.csv')
           if int(r['segment']) in links}
    changes=[(int(r['tick']),int(r['new'])) for r in rows(folder/'actions.csv') if r['new']!=r['old']]
    records=list(rows(folder/'arrivals.csv'))
    info=verify(records,list(rows(folder/'arrivals-stopped.csv')),changes,links,lanes)
    write_csv(out/'arrivals.csv',list(records[0]),(r.values() for r in records))
    return info
