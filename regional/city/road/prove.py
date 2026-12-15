"""Independent proof from action, body, path, mapping, route and lifetime ledgers.
The request schedule is scripted. No decision quality or traffic benefit is inferred.
"""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit import RUNS,EVID,audit,check,rows,write_csv,to_json,read_vehicles,digest
from spacing import screen
from side_turn import side_turn
from west import inlet
from stock import review as retention
from articulated import review as rail_review
from inside import audit as channel_review
from frontage import query_audit,local_endpoints
from phases import validate_phases
from admission import admission
from conditions import weather

VETO=('physical','parked','current','unknown','pending','reservations')
def nonempty(r):return any(int(r[k]) for k in VETO)

def withdrawal_time(checks,start,returning=False):
    """Reconstruct the earliest pair of clear pre-withdrawal scans, independently."""
    hits=0
    for t,row in checks.items():
        if t<start:continue
        check(int(row['state'])==(3 if returning else 0),'Changed before a safe withdrawal')
        free=all(int(row[k])==0 for k in VETO if returning or k!='reservations')
        hits=hits+1 if free else 0
        if hits==2:return t
    raise ValueError('No withdrawal gap in observation period')

def ordered(file,end,same=False):
    previous=0
    for row in rows(file):
        tick=int(row['tick'])
        check(0<tick<=end and (tick>previous or same and tick==previous),'Clock on '+file.name)
        check(all(0<=int(row[k]) for k in VETO),'Invalid count on '+file.name)
        previous=tick
        yield row

def safety(folder,allow_cancel=False):
    end=int((folder/'survey.txt').read_text().splitlines()[1])
    checks={int(r['tick']):r for r in ordered(folder/'checks.csv',end)}
    protected={int(r['tick']):r for r in ordered(folder/'protection.csv',end)}
    events=list(ordered(folder/'actions.csv',end,True))
    check(list(checks)==list(range(32,end+1,32)),'Missing reservation scan')
    planned=list((folder/'street.txt').read_text().splitlines())
    at,hold,drop=map(int,planned[2:5])
    settings={}
    if (folder/'gap.txt').is_file():
        check((folder/'gap.txt').read_text().strip()=='empty-return','Unrecognised gap policy')
        times={k:[int(e['tick']) for e in events if e['action']==k] for k in
               ('ASK','WITHDRAW','OPEN','ASK_RETURN','RETURN_WITHDRAW')}
        check(times['ASK']==[at],'Initial withdrawal request clock')
        actual=withdrawal_time(checks,at)
        check(times['WITHDRAW']==[actual],'Unexpected pre-withdrawal gap')
        settings=dict(scheduled=at,minimum_hold=hold,before_close_ticks=actual-at,return_wait_ticks=None)
        at=actual
        if times['OPEN']:
            opening,=times['OPEN']
            check(times['ASK_RETURN']==[opening+hold],'Return request clock')
            close=withdrawal_time(checks,opening+hold,True)
            check(times['RETURN_WITHDRAW']==[close],'Changed before borrowed bookings cleared')
            settings['return_wait_ticks']=close-opening-hold
            hold=close-opening
        else:check(not times['ASK_RETURN'] and not times['RETURN_WITHDRAW'],'Return without opening')
    else:check(not any(e['action'] in ('ASK','ASK_RETURN') for e in events),'Undeclared gap')
    allowed={('WITHDRAW',0,1),('RETURN_WITHDRAW',3,2),('RESTORED',1,0),
             ('INVERT_CLOSED',2,1),('INVERT_CLOSED',1,2),('OPEN',2,3),('CANCEL_SAME_DIRECTION',1,0)}
    by_tick=defaultdict(list)
    for e in events:by_tick[int(e['tick'])].append(e)
    state=0;armed=None;returning=False;clock=0
    opened=None;restored=None;cancelled=None;dwell=[]
    counts=Counter(r['action'] for r in events)
    check(counts['DROP']==int(drop>=0) and counts['WITHDRAW']==1,'Withdrawal record')
    for t in range(1,end+1):
        gated=state in (1,2)
        check(gated==(t in protected),f'Body record coverage at {t}')
        # The pre-action scan at the request tick precedes DROP on that same tick.
        signal=t<=at or drop<0 or t>=at+drop
        if gated:
            r=protected[t]
            check(int(r['state'])==state and bool(int(r['returning']))==returning,'Protected state')
            check(bool(int(r['signal']))==signal and bool(int(r['armed']))==(armed is not None),'Hold state')
            check(int(r['scan'])==(t%32==0),'Reservation scan cadence')
            if not signal or nonempty(r):
                clock=0
                if armed is not None:
                    check(any(e['action']=='PROTECTED_HOLD' for e in by_tick[t]),'No immediate abort on incursion')
        if t%32==0:
            c=checks[t]
            check(int(c['state'])==state and int(c['returning'])==int(returning),'Scan state')
            check(bool(int(c['available']))==signal,'Fault input')
            check(int(c['units'])>0,'Path pool missing')
            if gated:
                check(all(c[k]==protected[t][k] for k in VETO),'Scan disagrees with body or path result')
            clock=clock+1 if gated and signal and not nonempty(c) else 0
            check(int(c['consecutive'])==clock,'Clear streak mismatch')
            check(sum(e['action']=='NO_SIGNAL' for e in by_tick.get(t,[]))==int(gated and not signal),'Fault acknowledgement')
        for e in by_tick.get(t,[]):
            action=e['action'];old=int(e['old']);new=int(e['new'])
            check(old==state and ((old==new and action in ('ASK','ASK_RETURN','PROTECTED_HOLD','DROP','NO_SIGNAL','CLEAR_WAIT','REARM'))
                  or (action,old,new) in allowed),'Illegal action '+action)
            reading=checks.get(t,protected.get(t))
            check(reading is not None and all(int(e[k])==int(reading[k]) for k in VETO),'Action mismatch '+action)
            check(t%32==0 or action=='PROTECTED_HOLD','Off-cadence action')
            if action in ('CLEAR_WAIT','REARM','INVERT_CLOSED','OPEN','RESTORED'):
                check(t%32==0 and signal and clock>=2 and not nonempty(e) and not nonempty(checks[t]),'Unsafe transition '+action)
            if action=='WITHDRAW':
                check(t==at and not returning,'Scripted request')
            elif action=='DROP':
                check(t==at and old==1,'Drop at wrong time')
            elif action=='RETURN_WITHDRAW':
                check(opened is not None and t-opened==hold,'Hold interval');returning=True
            elif action in ('CLEAR_WAIT','REARM'):
                check(armed is None and gated,'Duplicate arming')
                armed=t
            elif action=='PROTECTED_HOLD':
                check(armed is not None and (not signal or nonempty(e)),'Spurious hold')
                armed=None
            elif action=='INVERT_CLOSED':
                check(armed is not None and t-armed>=416 and old==(2 if returning else 1),'Turn before dwell')
                dwell.append([armed,t,416])
                armed=t
            elif action in ('OPEN','RESTORED'):
                check(armed is not None and t-armed>=128 and returning==(action=='RESTORED'),'Early release')
                dwell.append([armed,t,128])
                armed=None
                if returning:restored=t
                else:opened=t
            elif action=='NO_SIGNAL':check(not signal and gated,'Bad signal refusal')
            elif action=='CANCEL_SAME_DIRECTION':
                check(allow_cancel and not returning and not opened and armed is None and signal and t>=end-hold-1536,
                      'Cancellation after reversal or before cut-off')
                cancelled=t
            if old!=new:clock=0
            state=new
    if cancelled:
        check(state==0 and counts['INVERT_CLOSED']==counts['RETURN_WITHDRAW']==counts['OPEN']==0,'Cancellation with reversal')
    else:
        check(state==0 and restored and opened and at<opened<restored<end,'No completed and restored exchange')
        check(counts['INVERT_CLOSED']==2 and counts['OPEN']==counts['RESTORED']==counts['RETURN_WITHDRAW']==1,'Transfer count')
    blocked=sum(not int(r['signal']) for r in protected.values())
    if drop>0:check(blocked==drop-1 and (opened or cancelled)>=at+drop,'Missing fault refusal')
    return dict(request=at,hold=hold,drop=drop,opened=opened,restored=restored,cancelled=cancelled,frames=end,
       immediate_holds=sum(e['action']=='PROTECTED_HOLD' for e in events),dwell=dwell,
       protection_ticks=len(protected),missing_signal_ticks=blocked,
       blocked_by_body=sum(int(r['physical'])>0 for r in protected.values()),
       blocked_by_path_scans=sum(int(r['reservations'])>0 for r in protected.values()),
       scans=len(checks),unknown_scans=sum(int(r['unknown'])>0 for r in checks.values()),
       raw_disputes=sum(int(r['disputed_positions']) for r in checks.values()),
       action_counts=dict(Counter(r['action'] for r in events)),**settings)

def reroutes(folder):
    requests={};observed=defaultdict(list)
    policy=(folder/'eligibility.txt').read_text().strip() if (folder/'eligibility.txt').is_file() else 'legacy'
    special={r['id'] for r in rows(folder/'fleet.csv') if r['name'] in ('Ambulance','Fire Truck','Police Car','Hearse')}
    seen=set()
    for r in rows(folder/'reroutes.csv'):
        key=(r['requested'],r['identity'])
        if r['action']=='REQUEST':
            check(float(r['distance'])>=100 and r['same']=='1' and key not in requests,'Unsafe routing request')
            if policy!='legacy':
                check(r['identity'] not in seen and float(r['distance'])>=150 and int(r['tracked_age'])>=256 and r['block']=='0','Duplicate or unqualified repath')
                seen.add(r['identity'])
            if policy in ('Verified','Civil','Stable'):
                check(int(r['ai_target'])!=0 and r['ai_target']==r['current_ai_target'] and float(r['advance'])>=8,'Unverified AI target or progress')
                if policy in ('Civil','Stable'):
                    check(r['model'] not in special and int(r['flags'])&192==0,'Emergency or service vehicle')
                if policy=='Stable':
                    check(int(r['flags'])&(67108864|512|2048)==0,'Congested, stopped or arriving before repath')
            requests[key]=r
        else:
            check(key in requests and r['action']=='CHECK','Missing request')
            observed[key].append(r)
    def resolved(x):
        return (x['same']=='1' and x['source']==x['new_source'] and x['target']==x['new_target'] and
                x.get('ai_target')==x.get('current_ai_target') and x['failed']=='0' and x['ready']=='1' and x['still_uses']=='0')
    results=[]
    for key,q in requests.items():
        follow=observed[key]
        check([int(x['tick'])-int(q['tick']) for x in follow]==list(range(32,257,32)),'Missing routing follow-up')
        results.append(dict(tick=int(q['tick']),identity=int(q['identity']),vehicle=int(q['vehicle']),
            target=int(q['target']),distance_m=float(q['distance']),replanned_first=int(resolved(follow[0])),
            no_longer_tracked=int(any(x['same']=='0' for x in follow)),
            changed_od=int(any(x['same']=='1' and (x['new_source']!=q['source'] or x['new_target']!=q['target'] or
                x.get('current_ai_target')!=q.get('ai_target')) for x in follow)),
            failed=int(any(x['same']=='1' and x['failed']=='1' for x in follow)),
            confirmed_all=int(all(map(resolved,follow)))))
    return {k:sum(x[k] for x in results) for k in ('replanned_first','no_longer_tracked','changed_od','failed','confirmed_all')}|{'requests':len(results)},results

def mapping(folder,control=None):
    strip=list(rows(folder/'strip.csv'))
    ids=[s['lane_id'] for s in strip]
    segments=[r['segment'] for r in strip]
    report=[]
    for suffix in ('','-borrowed','-end'):
        lanes=list(rows(folder/('lanes'+suffix+'.csv')))
        data={r['id']:r for r in lanes}
        order=ids if suffix=='-borrowed' else ids[::-1]
        turns=list(rows(folder/('turns'+suffix+'.csv')))
        entering=[r for r in turns if r['target']==order[0] and data[r['lane']]['segment'] not in segments]
        leaving=[r for r in turns if r['lane']==order[-1] and r['to_segment'] not in segments]
        edges={(r['lane'],r['target']) for r in turns}
        for a,b in zip(order,order[1:]):
            check(data[a]['b']==data[b]['a'],'Broken directional movement')
        linked=all((a,b) in edges for a,b in zip(order,order[1:]))
        for s in strip:
            v=data[s['lane_id']]
            check(v['segment']==s['segment'] and v['slot']==s['slot'],'Wrong lane slot')
        signature={k:(r['segment'],r['slot'],r['a'],r['b']) for k,r in data.items()}
        if suffix=='':
            original=signature
        else:
            check(signature.keys()==original.keys(),'Lane replacement')
            for k,value in signature.items():
                v=original[k]
                check(value==((v[0],v[1],v[3],v[2]) if suffix=='-borrowed' and k in ids else v),'Network delta outside design')
        report.append(dict(phase=suffix.lstrip('-') or 'original',ids=list(map(int,order)),
           entry_lanes=sorted({int(x['lane']) for x in entering}),exit_lanes=sorted({int(x['target']) for x in leaving}),
           connected=linked,net_lanes=len(lanes),net_transitions=len(turns)))
    queries=defaultdict(list)
    for r in rows(folder/'routes.csv'):
        queries[int(r['tick'])].append(r)
    check(len(queries)==3,'Probe coverage')
    for j,((tick,q),m) in enumerate(zip(sorted(queries.items()),report)):
        if control is not None:
            check(tick==(0,control['opened'],control['restored'])[j]+128,'Unexpected routing probe time')
        direction=segments if j==1 else list(reversed(segments))
        check(all(int(r['state'])==(3 if j==1 else 0) and r['from']==direction[0] and r['to']==direction[-1]
                  for r in q),'Probe phase or endpoints')
        dedup=[]
        for r in q:
            if not dedup or dedup[-1]!=int(r['lane']):dedup.append(int(r['lane']))
        m.update(query_t=tick,route=dedup,route_verified=dedup==m['ids'] and all(r['ready']=='1' for r in q))
    return report,strip

def rows_out(path,records):
    if records:
        write_csv(path,list(records[0]),([r[k] for k in records[0]] for r in records))

def traversals(folder,strip,control,trace=None,ends=None):
    # The usual city observer and physical guard are different callbacks.
    # Join only at common eight-tick snapshots and require both to identify
    # the same car on the physical lane. Project coordinates independently.
    cars=read_vehicles(folder)
    prefix=0.
    coords={}
    keep=np.zeros(len(cars),bool)
    for s in strip:
        seg=int(s['segment'])
        slot=int(s['slot'])
        keep|=(cars['segment']==seg)&(cars['slot']==slot)
        a,b=[np.array([float(s[k+'x']),float(s[k+'z'])]) for k in ('a','b')]
        if not int(s['positive']):a,b=b,a
        coords[seg]=(prefix,a,(b-a)/np.linalg.norm(b-a),float(s['length']),slot,int(s['lane_id']))
        prefix+=float(s['length'])
    chosen={(int(r['t']),int(r['vehicle'])):r for r in cars[keep]}
    if ends is not None:ends.extend(local_endpoints(folder,control,chosen,coords))
    paths=defaultdict(list)
    for p in rows(folder/'witness.csv'):
        t=int(p['tick']);v=int(p['vehicle'])
        if t%8 or p['assigned']!='1' or p['intersect']!='1' or float(p['distance'])>1.35:continue
        if t<=control['request']:phase='original'
        elif control['opened']<t<=control['opened']+control['hold']:phase='borrowed'
        elif t>control['restored']:phase='restored'
        else:continue
        row=chosen.get((t,v))
        if row is None:continue
        seg=int(p['segment'])
        m,a,f,length,slot,lane=coords[seg]
        check(seg==int(row['segment']) and slot==int(row['slot']) and lane==int(p['lane_id']),'Segment witness mismatch')
        check(int(p['state'])==(3 if phase=='borrowed' else 0),'State witness mismatch')
        check(int(row['path'])==int(p['path'])>0,'Path ID mismatch')
        pt=np.array([int(row['x10']),int(row['z10'])])/10.
        check(np.linalg.norm(pt-np.array([float(p['x']),float(p['z'])]))<.08,'Position witness mismatch')
        z=float(np.dot(pt-a,f))
        if z<0 or z>length or np.linalg.norm(pt-a-z*f)>1.5:continue
        progress=m+z
        station=progress if phase=='borrowed' else prefix-progress
        along=float(p['along'])*(1 if phase=='borrowed' else -1)
        paths[phase,int(row['identity']),v].append(dict(tick=t,seg=seg,lane=lane,station=station,x=pt[0],z=pt[1],
            path=int(row['path']),projected_velocity=along))
    # An adjacent lane, path-only match, stationary car, or crossing manoeuvre
    # cannot satisfy the through criterion. Count distinct observed lifetimes.
    seen={k[1] for k in paths}
    history=defaultdict(list)
    for row in cars[np.isin(cars['identity'],list(seen))]:
        history[int(row['identity'])].append((int(row['t']),int(row['segment']),int(row['slot'])))
    summary={}
    evidence=[]
    for phase,suffix in (('original',''),('borrowed','-borrowed'),('restored','-end')):
        ids={(int(r['segment']),int(r['slot'])):int(r['id']) for r in rows(folder/('lanes'+suffix+'.csv'))} if any(k[0]==phase for k in paths) else {}
        turns={(int(r['lane']),int(r['target'])):r['type'] for r in rows(folder/('turns'+suffix+'.csv'))} if ids else {}
        for (which,identity,v),p in paths.items():
            if which!=phase:continue
            first,last=p[0],p[-1]
            displacement=last['station']-first['station']
            dx=np.diff([k['station'] for k in p])
            gap=np.diff([k['tick'] for k in p])
            section_count=len({k['seg'] for k in p})
            moving=displacement>=8
            through=(section_count==len(strip) and first['station']<=prefix*.25 and last['station']>=prefix*.75
                     and displacement>=prefix*.68 and len(p)>=4 and min(dx)>=-1 and max(gap)<=80)
            earlier=[(s,ids.get((s,k),0)) for t,s,k in history[identity] if 0<first['tick']-t<=192 and s and s not in coords]
            later=[(s,ids.get((s,k),0)) for t,s,k in history[identity] if 0<t-last['tick']<=192 and s and s not in coords]
            entry,entry_lane=earlier[-1] if earlier else (0,0)
            leave,exit_lane=later[0] if later else (0,0)
            legs=[entry_lane]+[p[0]['lane']]+[b['lane'] for a,b in zip(p,p[1:]) if a['lane']!=b['lane']]+[exit_lane]
            transitions=[turns.get(edge,'missing') for edge in zip(legs,legs[1:])]
            aligned=all(r['projected_velocity']>=-.1 for r in p) and any(r['projected_velocity']>.1 for r in p)
            linked=through and 'missing' not in transitions and aligned
            if trace is not None and through:
                for sample in p:
                    trace.append(dict(phase=phase,identity=identity,vehicle=v,**sample))
            evidence.append(dict(phase=phase,identity=identity,vehicle=v,first=first['tick'],last=last['tick'],samples=len(p),
                sections=section_count,entry=entry,exit=leave,entry_lane=entry_lane,exit_lane=exit_lane,
                lanes=' '.join(map(str,legs)),transitions=' '.join(transitions),linked=int(linked),direction_ok=int(aligned),
                first_m=round(first['station'],2),last_m=round(last['station'],2),signed_m=round(displacement,2),
                first_x=first['x'],first_z=first['z'],last_x=last['x'],last_z=last['z'],
                max_gap=int(max(gap,default=0)),min_step_m=round(float(min(dx,default=0)),2),moving=int(moving),
                through=int(through),connected=int(through and bool(earlier) and bool(later)),opposed=int(displacement<=-8)))
        selected=[x for x in evidence if x['phase']==phase]
        summary[phase]={k:sum(r[k] for r in selected) for k in ('moving','through','connected','linked','opposed')}|{'touched':len(selected)}
    return summary,evidence

def examine(folder,out):
    check(folder.name.isalnum() or folder.name.replace('-','').replace('_','').isalnum(),'Run label')
    game=audit(folder)
    control=safety(folder)
    maps,strip=mapping(folder,control)
    traces=[];ends=[]
    actors,individual=traversals(folder,strip,control,traces,ends)
    routing,followups=reroutes(folder)
    verdict=all(v['route_verified'] and v['entry_lanes'] and v['exit_lanes'] and v['connected'] for v in maps)
    verdict=bool(verdict and actors['borrowed']['linked']>0 and actors['borrowed']['opposed']==0
        and actors['original']['moving']>0 and actors['restored']['moving']>0)
    overlap=None; expanded=False
    if (folder/'footprints.csv').exists():
        spacing,contacts,scope=screen(folder)
        overlap=sum(v['opposing_overlap_pairs'] for state,v in spacing.items() if state!=0)
        expanded=scope['scope']=='all_assigned'
        to_json(out/'proximity.json',spacing)
        to_json(out/'coverage.json',scope)
        rows_out(out/'contacts.csv',contacts)
    interior=sum(r['interior'] for r in ends)
    access=query_audit(folder)
    followup_ok=(routing['requests']==routing['confirmed_all'])
    fence=admission(folder)
    gate_ok=not (folder/'drain.txt').exists() or bool(fence and fence['verified'])
    movement_ok=bool(verdict and expanded and overlap==0 and not interior)
    junction=side_turn(folder,individual)
    junction_ok=junction is None or junction['verified']
    approach=inlet(folder,individual)
    if approach is not None:junction_ok=junction_ok and approach['verified']
    rail=rail_review(folder,out,strip,control['frames'])
    rail_ok=rail is None or rail['verified']
    access_channel=channel_review(folder,out,control)
    channel_ok=access_channel is None or access_channel['verified']
    parked=retention(folder,out)
    stock_ok=parked is None or parked['verified']
    report=dict(schedule='scripted',guard=control,network=maps,vehicles=actors,repath=routing,
        dry_condition=weather(folder),
        endpoint_rule=access,interior_endpoint_events=interior,signal_control=validate_phases(folder),
        mechanical_sequence_and_traffic=verdict,opposing_overlap_pair_samples=overlap,
        expanded_screen=expanded,movement_screen_passed=movement_ok,upstream_followup_passed=followup_ok,
        search_gate=fence,search_gate_passed=gate_ok,
        mechanism_verified=movement_ok and followup_ok and gate_ok and junction_ok and rail_ok and channel_ok and stock_ok)
    if parked is not None:report['parked_retention']=parked
    if rail:
        report['rail']=rail
        report['internal_access']=access_channel
    if junction:
        report['side_turn']=junction
        rows_out(out/'side-turn.csv',list(rows(folder/'side-turn.csv')))
    if approach is not None:
        report['west_inlet']=approach
        rows_out(out/'west.csv',list(rows(folder/'west.csv')))
    rows_out(out/'vehicles.csv',individual)
    rows_out(out/'samples.csv',traces)
    rows_out(out/'endpoints.csv',ends)
    rows_out(out/'routing.csv',followups)
    for f in ('actions','strip','routes'):
        rows_out(out/(f+'.csv'),list(rows(folder/(f+'.csv'))))
    to_json(out/'verification.json',report)
    to_json(out/'audit.json',game)
    print(folder.name,report['mechanism_verified'],control['opened'],control['restored'],actors,routing)
    return report

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('names',nargs='+')
    cli.add_argument('--out',type=Path,default=EVID/'street')
    cli.add_argument('--require',action='store_true')
    opt=cli.parse_args()
    for name in opt.names:
        result=examine(RUNS/name,opt.out/name)
        if opt.require:check(result['mechanism_verified'],'Mechanism incomplete')
if __name__=='__main__':main()
