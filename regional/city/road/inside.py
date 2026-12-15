"""Verify all three internal junctions and curb offer scopes during rail tests."""
import numpy as np
from audit import check,rows,read_vehicles,write_csv
SEG=(35778,5620,35006,2739)
MID=(9519,7715,10595)
NS=18

def wanted(lanes,west=False):
    lookup={(int(r['segment']),int(r['slot'])):int(r['id']) for r in lanes if int(r['segment']) in SEG}
    edges=set()
    for node,left,right in zip(MID,SEG,SEG[1:]):
        if west:
            edges.add((node,lookup[right,6],lookup[left,6]))
            edges.add((node,lookup[left,4],lookup[right,4]))
            edges.update((node,lookup[right,k],lookup[left,target]) for k in (5,7) for target in (5,7))
        else:
            edges.add((node,lookup[left,7],lookup[right,7]))
            edges.add((node,lookup[right,5],lookup[left,5]))
            edges.update((node,lookup[left,k],lookup[right,target]) for k in (4,6) for target in (4,6))
    check(len(edges)==NS,'Repeated interior connector')
    return edges

def channel(rows_,stages,lanes,opened,withdrawn,partial=False,west=False):
    interval=range(opened+32,withdrawn+1,32)
    plan=[(0,'BASE'),(opened,'ON')]+[(t,'SAMPLE') for t in interval]+[(withdrawn,'CLEANUP' if partial else 'OFF')]
    check([(int(r['tick']),r['event']) for r in rows_]==plan,'Channel scan coverage')
    for r in rows_:
        n=NS if r['event'] in ('ON','SAMPLE') else 0
        check((int(r['owned']),int(r['connections']),int(r['mismatched']),int(r['uturn_changed']))==(n,n,0,0),
              'TM:PE channel readback')
    a,b,c=stages
    if partial:check(a and b==c,'Incomplete end-of-run channel')
    else:check(a and a==c,'Restored interior links')
    goal=wanted(lanes,west)
    return dict(incomplete=partial,expected=len(goal),routed=len(b),missing=sorted(goal-b),extra=sorted(b-goal),
        reads=len(interval),before=len(a),after=len(c),registered=bool(goal==b),verified=bool(goal==b and not partial))

def parking(ledger,states,withdraw,restore):
    fields=('offers','declined','existing','present','added','removed')
    expected=[1]+sorted(states)
    check([int(v['tick']) for v in ledger]==expected,'Curb snapshot coverage')
    history=[]
    for v in ledger:
        t=int(v['tick'])
        phase=int(v['state'])
        active=withdraw<t<=restore
        check((t==1 and phase==0 or t in states and phase==states[t]) and
              int(v['blocked'])==int(active)==int(phase!=0),'Curb window')
        cur={k:int(v[k]) for k in fields}
        check(min(cur.values())>=0 and cur['declined']<=cur['offers'],'Invalid curb counts')
        if history:
            prev=history[-1]
            check(all(prev[k]<=cur[k] for k in fields if k!='present'),'Decreasing curb total')
            check(cur['present']==history[0]['present']+cur['added']-cur['removed'],'Curb stock imbalance')
            offers=cur['offers']-prev['offers']
            declined=cur['declined']-prev['declined']
            check(declined==(offers if active else 0),'Offer outside the protected window')
        else:check(not(cur['declined'] or cur['added'] or cur['removed']),'Curb initialisation')
        history.append(cur)
    at=history[expected.index(withdraw)];end=history[expected.index(restore)]
    first=history[expected.index(withdraw+32)]
    return dict(initial_stock=history[0]['present'],stock_at_withdrawal=at['present'],stock_at_restoration=end['present'],
        first_32_removals=first['removed']-at['removed'],first_32_additions=first['added']-at['added'],
        added_while_closed=end['added']-at['added'],removed_while_closed=end['removed']-at['removed'],
        final_stock=history[-1]['present'],offers=history[-1]['offers'],declined=history[-1]['declined'],
        existing_queries=history[-1]['existing'],readback=True)

def traffic(folder,out,t0,t1,original,changed):
    """Describe all relevant native lifetimes. Never count disappearance as successful parking."""
    fleet={int(r['id']):r['name'] for r in rows(folder/'fleet.csv')}
    cars=read_vehicles(folder)
    at=(cars['t']>t0)&(cars['t']<=t1)
    near=cars[at & np.isin(cars['segment'],SEG)]
    ids=set(map(int,np.unique(near['identity'])))
    cohort={int(r['identity']):r for r in rows(folder/'life.csv') if r['kind']=='enter' and int(r['identity']) in ids}
    terminal={int(r['identity']):r for r in rows(folder/'terminals.csv') if int(r['identity']) in ids}
    check(set(cohort)==ids==set(terminal),'Incomplete corridor lifetimes')
    path={int(r['identity']):[] for r in near}
    for r in near:path[int(r['identity'])].append(r)
    observed=[]
    west=(folder/'reverse.txt').is_file()
    loan_lane,outer,walk=(6,4,0) if west else (7,5,1)
    for ident,h in sorted(path.items()):
        start=cohort[ident];last=terminal[ident]
        model=fleet[int(start['model'])]
        open_trip=[v for v in h if original<int(v['t'])<=changed]
        during=[int(v['slot']) for v in open_trip]
        donor=outer in during
        loan=loan_lane in during
        # A lifetime can leave the four links and come back from another
        # direction. Separate that observation from a consecutive slot change
        # inside the projected span. The full physical check is independent.
        internal=[(u,v) for u,v in zip(open_trip,open_trip[1:])
                  if int(v['t'])-int(u['t'])==8 and loan_lane in (int(u['slot']),int(v['slot']))
                  and int(u['slot'])!=int(v['slot']) and {int(u['slot']),int(v['slot'])}<={4,5,6,7}
                  and any(-7110<=int(p['x10'])<=-4390 for p in (u,v))]
        crossings=sum(outer in (int(u['slot']),int(v['slot'])) for u,v in internal)
        next_park=[v for v in h if int(v['slot'])==outer and int(v['next_slot'])==walk and
                   v['segment']==v['next_seg']]
        sequence=[]
        for item in h:
            turn=str(item['segment'])+'/'+str(item['slot'])
            if not sequence or sequence[-1]!=turn:sequence.append(turn)
        observed.append(dict(identity=ident,vehicle=start['id'],model=model,from_building=start['from_building'],
            to_building=start['to_building'],first=h[0]['t'],last=h[-1]['t'],samples=len(h),status=last['status'],
            last_seen=last['last_tick'],direction_mix=int(donor and loan),uses_loan=int(loan),uses_donor=int(donor),
            toward_curb=int(bool(next_park)),direct_crossings=crossings,loan_transfers=len(internal),slots=' '.join(sequence)))
    if observed:write_csv(out/'access_traffic.csv',list(observed[0]),(r.values() for r in observed))
    return dict(drivers=len(observed),toward_curb=sum(r['toward_curb'] for r in observed),
                mixed_ids=[r['identity'] for r in observed if r['direction_mix']],
                direct_crossings=sum(r['direct_crossings'] for r in observed),
                loan_transfers=sum(r['loan_transfers'] for r in observed),
                ambulance_ids=[r['identity'] for r in observed if r['model']=='Ambulance'])

def audit(folder,out,control,partial=False):
    if not (folder/'rail.txt').is_file():return None
    changes={v['action']:int(v['tick']) for v in rows(folder/'actions.csv')}
    a,b=changes['OPEN'],control['frames'] if partial else changes['RETURN_WITHDRAW']
    withdraw,restore=changes['WITHDRAW'],control['frames'] if partial else changes['RESTORED']
    test=traffic(folder,out,withdraw,restore,a,b)
    result=dict(traffic=test,incomplete=partial,verified=not partial and not test['direct_crossings'])
    if (folder/'channel.txt').exists():
        check((folder/'channel.txt').read_text().strip()=='inside-v1','Unexpected internal access')
        def edges(suffix):
            return {(int(v['node']),int(v['lane']),int(v['target'])) for v in rows(folder/('turns'+suffix+'.csv'))
                    if int(v['node']) in MID}
        records=list(rows(folder/'channel.csv'))
        stats=channel(records,[edges(k) for k in ('','-borrowed','-end')],rows(folder/'lanes-borrowed.csv'),a,b,partial,(folder/'reverse.txt').is_file())
        result.update(channel=stats,verified=result['verified'] and stats['verified'] and not test['loan_transfers'])
        write_csv(out/'channel.csv',list(records[0]),(r.values() for r in records))
    else:check(not (folder/'channel.csv').exists(),'Missing channel settings')
    from arrivals import review as arrival_review
    arrivals=arrival_review(folder,out,SEG)
    if arrivals is not None:
        result.update(arrivals=arrivals,verified=result['verified'] and arrivals['verified'])
    if (folder/'curb-freeze.txt').exists():
        check((folder/'curb-freeze.txt').read_text().strip()=='new-offers-v1' and
              (folder/'curb-stopped.txt').read_text().strip()=='released','Parking policy or release')
        records=list(rows(folder/'curb.csv'))
        states={int(v['tick']):int(v['state']) for v in rows(folder/'checks.csv')}
        check(len(states)==control['frames']//32,'Missing curb clock')
        result['parking']=parking(records,states,withdraw,restore)
        # Reject an abrupt loss of the entire initial stock after a road edit.
        # The finer transition audit tests each identity separately when enabled.
        p=result['parking']
        p['empty_after_refresh']=p['stock_at_withdrawal']>0 and p['first_32_removals']>=p['stock_at_withdrawal']
        result['verified']=result['verified'] and not p['empty_after_refresh']
        if partial:p['stock_at_end']=p.pop('stock_at_restoration')
        write_csv(out/'curb.csv',list(records[0]),(r.values() for r in records))
    else:check(not (folder/'curb.csv').exists(),'Undeclared parking policy')
    return result
