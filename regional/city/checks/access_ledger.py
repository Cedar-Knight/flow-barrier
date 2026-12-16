"""Independent access checks for site 3. Always count searches separately from trips."""
from collections import defaultdict
import sys
from pathlib import Path
from hashlib import sha256
sys.path.insert(0,str(Path(__file__).resolve().parent))
from incident_ledger import check,read,table


LINKS=(35778,5620,35006,2739)


def gate_counts(folder):
    changes=[(int(r['tick']),int(r['new'])) for r in table(folder/'actions.csv') if r['new']!=r['old']]
    stamps=[(32,0)]+changes
    combined=table(folder/'arrivals.csv')
    refs={}
    def count(side):
        source=combined if side=='arrivals' else table(folder/'departures.csv')
        samples=[s for s in source if side=='departures' or s['from']=='1']
        check(len(samples)==4*len(stamps),'Missing access tests')
        blocked=tests=0
        for i,q in enumerate(samples):
            t,state=stamps[i//4]
            seg=LINKS[i%4]
            check((t,state,seg)==tuple(map(int,(q['tick'],q['state'],q['segment']))),'Access probe clock')
            tests+=int(state!=0)
            calls=int(q['blocked'])
            check(int(q['tests'])==tests and calls>=blocked and (t!=32 or calls==0),'Access event count')
            blocked=calls
        if side=='departures':
            main=[s for s in combined if s['from']=='5']
            check(len(main)==len(samples) and all(all(m[k]==d[k] for k in ('tick','state','segment','ok','to','lane'))
                  for m,d in zip(main,samples)),'Extra probe record')
        if (folder/(side+'-stopped.csv')).is_file():
            check(table(folder/(side+'-stopped.csv'))==[dict(tests=str(tests),blocked=str(blocked))],'Stop counters')
        return blocked
    outward=(folder/'departures.csv').is_file()
    check(len(combined)==16*len(stamps) and outward==(folder.name=='railF4'),'Curb test coverage')
    for index,r in enumerate(combined):
        from_slot=(0,1,4,5)[index%4]
        seg=LINKS[(index//4)%4]
        t,stage=stamps[index//16]
        key=seg,from_slot
        check(tuple(int(r[k]) for k in ('segment','from','tick','state'))==(seg,from_slot,t,stage),'Readback order')
        value=tuple(int(r[k]) for k in ('ok','to','lane'))
        if t==32:
            check(value[0]==1 and value[1]=={0:4,1:5,4:0,5:1}[from_slot] and value[2]>0,'Original curb')
            refs[key]=value
        disabled=stage and (from_slot==1 or outward and from_slot==5)
        check(value==((0,-1,0) if disabled else refs[key]),'Curb readback')
    return count('arrivals'),count('departures') if outward else None


def windows(polls,terminal,begin,finish):
    check(finish>begin and not ((finish-begin)%32),'Nonuniform opening clock')
    sample=[r for r in polls if begin<int(r['tick'])<=finish]
    check([int(x['tick']) for x in sample]==list(range(begin+32,finish+1,32)),'Missing opening check')
    curb={int(r['tick']):r for r in terminal}
    tally={k:0 for k in ('neither','route_only','curb_only','both')}
    alone=0
    for s in sample:
        tick=int(s['tick'])
        count=int(s['pending'])
        row=curb.get(tick)
        if terminal:
            check(row is not None and int(row['terminals'])+int(row['path_pending'])==count,
                  'Missing curb audit or pending count')
        held=int(s['reservations'])>0
        nearby=int(row['terminals']) if row else 0
        tally[('neither','route_only','curb_only','both')[int(held)+2*int(nearby>0)]]+=1
        if nearby and not held and count==nearby and int(s['available']) and not any(
                int(s[x]) for x in ('physical','parked','current','unknown')):
            alone+=1
    check(sum(tally.values())==len(sample) and alone<=tally['curb_only'],'Repeated clock')
    return dict(polls=len(sample),curb_without_other_lane_veto=alone,**tally)


def denial_window(folder,details):
    import gzip,csv,io
    f=folder/'opening_checks.csv.gz'
    raw=gzip.decompress(f.read_bytes())
    check(sha256(raw).hexdigest()==read(folder/'audit.json')['files']['checks.csv'],'Clearance origin')
    polls=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    term=table(folder/'curb-screen.csv') if details['end_guard'] else []
    check(bool(term)==bool(details['end_guard']),'Missing curb screen')
    return windows(polls,term,details['withdrawn'],details.get('opened') or details.get('cancelled') or details['planned'])


def describe(folder):
    details=read(folder/'account.json')
    end=details.get('restored') or details.get('cancelled') or details['planned']
    start=details['withdrawn']
    source=table(folder/'first_positions.csv')
    first={int(r['identity']):r for r in source}
    check(len(first)==len(source) and all(0<=int(r['start'])<=int(r['t'])<=details['planned']
          and int(r['t'])%8==0 for r in source),'First positions')
    active=[r for r in source if start<int(r['start'])<=end and int(r['t'])<=end]
    new=[r for r in active if int(r['t'])-int(r['start'])<=7]
    side=[r for r in new if int(r['segment']) in LINKS and r['slot']=='5']
    # The game's 32 m road is centred at z = -320.3123 m. Use a conservative
    # threshold beyond -304.3 m to allow for 0.1 m coordinate rounding.
    curb=[int(r['identity']) for r in side if -7109<=int(r['x10'])<=-4391 and int(r['z10'])>=-3042]
    paths=defaultdict(list)
    for r in table(folder/'linked_paths.csv'):
        paths[int(r['identity'])].append({k:int(v) for k,v in r.items()})
    visits=[r for r in table(folder/'vehicles.csv') if r['phase']=='borrowed' and r['linked']=='1'] if paths else []
    check(len(visits)==len(paths)==int(details.get('linked') or 0),'Missing linked vehicle')
    back=[]
    turns=[]
    for r in visits:
        n=int(r['identity'])
        q=paths[n]
        check(all(int(r['vehicle'])==s['vehicle'] for s in q) and
              all(q[0][k]==int(first[n][k]) for k in ['t','slot','segment','x10','z10']) and
              all(b['t']>a['t'] for a,b in zip(q,q[1:])),'Path identifier or order')
        t=int(r['first'])
        check(any(s['t']==t and s['slot']==7 and s['segment']==35778 for s in q),'Missing loan entry')
        prior=[s for s in q if s['t']<t]
        donor=[s for s in prior if s['segment'] in LINKS and s['slot']==5]
        if donor:
            back.append(n)
            exterior=[s for s in prior if s['t']>donor[-1]['t'] and s['segment'] not in LINKS and s['x10']< -7550]
            if exterior and min(s['x10'] for s in exterior)<donor[-1]['x10']-160:turns.append(n)
    a,d=gate_counts(folder) if details['arrival_gate'] else (None,None)
    return dict(start_exclusive=start,end_inclusive=end,exposure=end-start,opening=denial_window(folder,details),
                observed_new=len(active),first_within_8=len(new),slot5_first=len(side),
                outside_on_first=curb,through=len(paths),earlier_donor=sorted(back),
                went_west_outside=sorted(turns),arrival_steps=a,departure_steps=d)


def terminal_summary(folder):
    from math import hypot
    events={(int(r['tick']),int(r['unit'])) for r in table(folder/'curb-ends.csv') if int(r['tick'])%32==0}
    anchors=table(folder/'strip.csv')
    xs=[float(r[k]) for k in ('ax','bx') for r in anchors]
    zs=[float(r[k]) for k in ('az','bz') for r in anchors]
    check(len(xs)==8 and max(zs)-min(zs)<.01,'Unexpected strip orientation')
    incoming=defaultdict(list)
    order=set()
    for r in table(folder/'terminal_matches.csv'):
        t,u,ident=[int(r[k]) for k in ('tick','unit','identity')]
        check((t,u) in events and u in (int(r['path']),int(r['next_unit'])) and
              (t,u,ident) not in order and ident>0,'Unmatched curb path')
        order.add((t,u,ident))
        x,z=[int(r[k])/10 for k in ('x10','z10')]
        distance=round(hypot(max(min(xs)-x,x-max(xs),0.),z-zs[0]),2)
        incoming[t,u].append((ident,r['model'],distance,r['road'],int(r['vehicle'])))
    import csv,gzip
    with gzip.open(folder/'opening_checks.csv.gz','rt',encoding='utf-8-sig') as f:polls=list(csv.DictReader(f))
    checks={int(s['tick']):s for s in polls}
    counts={int(s['tick']):int(s['terminals']) for s in table(folder/'curb-screen.csv')}
    stats=read(folder/'account.json')
    opening=stats['opened'] or stats['cancelled'] or stats['planned']
    solo=[]
    for t,u in sorted(events):
        if not stats['withdrawn']<t<=opening:continue
        r=checks[t]
        if (not int(r['reservations']) and int(r['pending'])==counts[t] and int(r['available']) and
            not any(int(r[s]) for s in ('parked','physical','current','unknown'))):
            solo.append((t,u))
    unique=[(key,incoming[key][0]) for key in solo if len(incoming[key])==1]
    longest=None
    if unique:
        (tick,unit),(identity,kind,distance,road,vehicle)=max(unique,key=lambda s:s[1][2])
        longest=dict(tick=tick,unit=unit,identity=identity,model=kind,distance_m=distance,road=road,vehicle=vehicle)
    return dict(endpoint_polls=len(events),matched_polls=sum(bool(incoming[key]) for key in events),
                sole_scans=len({k[0] for k in solo}),sole_end_polls=len(solo),unique_sole=len(unique),
                unique_over_250m=sum(v[2]>250 for _,v in unique),farthest=longest)


def recovery(folder):
    s=read(folder/'account.json')
    info=read(folder/'audit.json')['files']
    route=table(folder/'routes.csv')
    a=s['cancelled']
    stamps=sorted({int(r['tick']) for r in route})
    check(stamps==[128,a+128] and all(r['ready']=='1' and r['state']=='0' and int(r['unit'])>0 for r in route),
          'Missing route before or after refusal')
    anchors={int(r['segment']):r for r in table(folder/'strip.csv')}
    prior=None
    for t in stamps:
        group=[r for r in route if int(r['tick'])==t]
        path=[tuple(int(r[k]) for k in ('from','to','segment','slot','lane','offset')) for r in group]
        check([v[2] for v in path]==[2739,2739,35006,5620,35778] and
              all(v[3]==7 and v[4]==int(anchors[v[2]]['lane_id']) and v[:2]==(2739,35778) for v in path)
              and len({q['unit'] for q in group})==1 and (prior is None or prior==path),'Restored route differs')
        prior=path
    check(sha256((folder/'routes.csv').read_bytes().replace(b'\n',b'\r\n')).hexdigest()==info['routes.csv'],
          'Route evidence changed')
    active=defaultdict(list)
    for q in table(folder/'after_cancel.csv'):
        seg=int(q['segment'])
        check(a<int(q['t'])<=s['planned'] and seg in anchors and q['slot']=='7','Invalid recovery sample')
        active[int(q['identity'])].append(q)
    step={}
    for n,observed in active.items():
        best=0
        prev=None
        for r in observed:
            x,z,t=int(r['x10'])/10,int(r['z10'])/10,int(r['t'])
            g=anchors[int(r['segment'])]
            placed=(float(g['bx'])<=x<=float(g['ax']) and abs(float(g['bz'])-z)<=1.5)
            if not placed:prev=None
            elif prev is None or t-prev[0]!=8 or x>prev[1]+.1 or prev[1]-x>15:
                prev=(t,x,x)
            else:
                best=max(best,prev[2]-x)
                prev=(t,x,prev[2])
        if best>=20:step[str(n)]=round(best,2)
    return dict(route_tick=stamps[-1],sampled=len(active),westbound_20m=step)


def verify(base):
    for path in sorted((base/'street').glob('*/cohort.json')):
        folder=path.parent
        receipt=read(path)
        audit=read(folder/'audit.json')
        check(receipt['source']=={k:audit['files'][k] for k in ('cars.bin','life.csv','actions.csv')} and
              sha256((folder/'first_positions.csv').read_bytes()).hexdigest()==receipt['first'] and
              sha256((folder/'linked_paths.csv').read_bytes()).hexdigest()==receipt['paths'] and
              describe(folder)==receipt['summary'],'Changed cohort')
        x=receipt['summary']
        if read(folder/'account.json')['cancelled']:
            log=read(folder/'recovered.json')
            check(recovery(folder)==log['screen'] and sha256((folder/'after_cancel.csv').read_bytes()).hexdigest()==log['samples']
                  and log['origin']==audit['files']['cars.bin'],'Recovery sample')
        if read(folder/'account.json')['end_guard']:
            proof=read(folder/'terminal_matches.json')
            check(proof['source']=={k:audit['files'][k] for k in
                  ('cars.bin','fleet.csv','life.csv','segments.csv','curb-ends.csv','strip.csv')} and
                  proof['excerpts']==sha256((folder/'terminal_matches.csv').read_bytes()).hexdigest() and
                  proof['summary']==terminal_summary(folder) and
                  proof['summary']['sole_scans']==x['opening']['curb_without_other_lane_veto'],
                  'Curb and lane vetoes differ')
        print('Prior donor   ',folder.name,len(x['earlier_donor']),'of',x['through'],'linked,',
              len(x['went_west_outside']),'left west of the site')


if __name__=='__main__':verify(Path(__file__).resolve().parents[1]/'evidence')
