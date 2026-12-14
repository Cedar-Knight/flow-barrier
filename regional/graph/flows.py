"""Evaluate route and timing preservation without pretending a path handoff is an arrival."""
from collections import Counter,defaultdict
from pathlib import Path
import math
import numpy as np

from records import check,read_vehicles,rows,write_csv,TICKS


def decode(g,cars):
    key=np.zeros((65536,256),np.int32)
    cell=np.zeros(max(g.lanes)+1,np.int32)
    for (s,b),i in g.by_slot.items():
        key[s,b]=i
        cell[i]=g.by_id[i]
    ids=key[cars['segment'],cars['slot']]
    return ids,cell[ids]


def sort_cars(cars):
    # A vehicle's rows are in increasing simulation tick order in the source file.
    return cars[np.argsort(cars['identity'],kind='stable')]


def fates(g,cars,folder,target):
    terminal={int(r['identity']):r for r in rows(folder/'terminals.csv')}
    events=list(rows(folder/'life.csv'))
    enter={int(r['identity']):r for r in events if r['kind']=='enter'}
    exit_t={int(r['identity']):int(r['tick']) for r in events if r['kind']=='exit'}
    first=np.flatnonzero(np.r_[True,np.diff(cars['identity'])!=0])
    end=np.r_[first[1:],len(cars)]
    bounds={int(cars['identity'][a]):(int(a),int(b)) for a,b in zip(first,end)}
    adjacent=cars['identity'][1:]==cars['identity'][:-1]
    x,y=cars[:-1],cars[1:]
    replaced=adjacent&(x['path']!=0)&(y['path']!=0)&(x['path']!=y['path'])
    chain=replaced&(x['next_unit']==y['path'])
    replacement=replaced&~chain
    move=adjacent&(x['segment']>0)&(y['segment']>0)&(x['segment']!=y['segment'])
    same_path=move&((x['path']==y['path'])|chain)
    expected=same_path&(x['next_seg']==y['segment'])
    # Stronger evidence for a changed route requires a new path AND a changed next segment
    # while the same observed vehicle is still on its current segment. It does not imply a cause.
    reroute=replacement&(x['segment']!=0)&(x['segment']==y['segment'])&(x['next_seg']>0)&(y['next_seg']>0)&(x['next_seg']!=y['next_seg'])
    changes=np.bincount(x['identity'][replacement],minlength=len(enter)+1)
    turns=np.bincount(x['identity'][reroute],minlength=len(enter)+1)
    follow=np.bincount(x['identity'][expected],minlength=len(enter)+1)
    def output():
        for i,r in enter.items():
            a,b=bounds.get(i,(0,0))
            state=terminal[i]['status']
            yield (i,r['id'],r['model'],r['tick'],r['from_building'],r['to_building'],exit_t.get(i,''),state,b-a,
                   int(cars['segment'][a]) if b>a else '',int(cars['segment'][b-1]) if b>a else '',
                   int(cars['next_seg'][b-1]) if b>a else '',changes[i],turns[i],follow[i],terminal[i]['target'],terminal[i]['distance10'])
    write_csv(target/'vehicle-fates.csv','identity vehicle model first_frame origin target disappeared status samples first_segment last_segment planned_next path_changes changed_next followed last_target last_distance10',output())
    fields='identity tick segment old_path new_path old_next new_next changed_next'
    write_csv(target/'path-changes.csv',fields,((x['identity'][j],y['t'][j],x['segment'][j],x['path'][j],y['path'][j],
                 x['next_seg'][j],y['next_seg'][j],int(reroute[j])) for j in np.flatnonzero(replacement)))
    return dict(exited_observation=len(exit_t),at_end=len(enter)-len(exit_t),adjacent_segment_changes=int(move.sum()),
                continued_existing_path=int(same_path.sum()),followed_planned_next=int(expected.sum()),
                advanced_to_next_unit=int(chain.sum()),other_path_changes=int(replacement.sum()),
                vehicles_changing_path=int((changes>0).sum()),replaced_with_different_next=int(reroute.sum()),
                changed_next_vehicles=int((turns>0).sum()))


def runs(cars,keys):
    begin=np.flatnonzero(np.r_[True,(cars['identity'][1:]!=cars['identity'][:-1])|(keys[1:]!=keys[:-1])])
    end=np.r_[begin[1:],len(cars)]
    return begin,end


def evaluate(g,folder,target):
    cars=sort_cars(read_vehicles(folder))
    raw_id,cell=decode(g,cars)
    report=fates(g,cars,folder,target)
    max_t=int(cars['t'].max())
    size=max(g.cells)+1
    compact=np.zeros(size,np.int32)
    order=np.zeros(size,np.int32)
    last=np.zeros(size,np.int32)
    for k,(e,pos) in g.placement.items():
        compact[k],order[k],last[k]=e,pos,g.edges[e][-1]
    edge=compact[cell]
    check(not np.any((raw_id==0)!=(edge==0)),'Lost mapped vehicle')
    report.update(unmapped_valid_path=int(((raw_id==0)&(cars['segment']!=0)).sum()),mapped=int((raw_id!=0).sum()))
    by_turn={(t.source,t.target):t.kind for t in g.turns}
    # A sample may skip very short roads. Keep non-adjacent and disallowed pairs visible.
    events=np.flatnonzero((cars['identity'][1:]==cars['identity'][:-1])&(cell[1:]!=cell[:-1])&(cell[1:]!=0)&(cell[:-1]!=0))
    transition=Counter()
    lane_counts=Counter()
    for i in events:
        a,b=int(raw_id[i]),int(raw_id[i+1])
        if (a,b) in by_turn:
            kind=by_turn[a,b]
        elif g.lanes[a].b==g.lanes[b].a:
            kind='no_forward_entry'
        else:
            kind='non_adjacent'
        transition[kind]+=1
        lane_counts[a,b,kind]+=1
    write_csv(target/'observed-turns.csv','lane target match observed',((*k,v) for k,v in sorted(lane_counts.items())))
    report['observed_turns']=dict(transition)
    # Reconstruct each original cell from the exported mapping, not the in-memory segment IDs.
    rmap={(int(r['edge']),int(r['order'])):int(r['cell']) for r in rows(target/'lane-map.csv')}
    unpack=np.zeros(size,np.int32)
    for k,(e,p) in g.placement.items():unpack[k]=rmap[e,p]
    restored=unpack[cell]
    check(np.array_equal(cell,restored),'Cell round trip failed')
    stopped=cars['v100']<10
    stops=np.bincount(cell[stopped],minlength=size)
    again=np.bincount(restored[stopped],minlength=size)
    loads=np.bincount(cell,minlength=size)
    ranking=sorted(g.cells,key=lambda k:(-int(stops[k]),k))
    # Record a location per original cell. Tied hot spots are ordered by original ID.
    write_csv(target/'bottlenecks.csv','rank segment from_node to_node edge order near_stop_records mapped_near_stop_records records',
              ((j+1,k//2,*g.cells[k],compact[k],order[k],stops[k],again[k],loads[k]) for j,k in enumerate(ranking)))
    report['hot_segment']=ranking[0]//2 if stops[ranking[0]] else None
    report['hot_cell']=int(ranking[0]) if stops[ranking[0]] else None
    report['hot_samples']=int(stops[ranking[0]])
    report['unmatched_stops']=int(stops[0])
    report['stop_cell_l1']=int(abs(stops[1:]-again[1:]).sum())
    # Reference ledger from original-cell boundary events, independent of run-length compression.
    enter=Counter(); leave=Counter(); open_trip={}; spans={}
    unknown=censored=0
    breaks=np.flatnonzero((cars['identity'][1:]==cars['identity'][:-1])&(cell[1:]!=cell[:-1]))
    for i in breaks:
        approach,dest=int(cell[i]),int(cell[i+1])
        a,b=int(compact[approach]),int(compact[dest])
        v,t=int(cars['identity'][i+1]),int(cars['t'][i+1])
        if not (a and b):
            if v in open_trip:censored+=1
            open_trip.pop(v,None)
            continue
        if a==b:
            if order[dest]!=order[approach]+1:
                unknown+=1
                open_trip.pop(v,None)
            continue
        if g.cells[approach][1]!=g.cells[dest][0]:
            open_trip.pop(v,None)
            continue
        if approach==last[approach]:
            leave[a,t//256]+=1
            if v in open_trip and open_trip[v][0]==a:
                start=open_trip[v][1]
                spans[v,a,start]=t-start
        open_trip.pop(v,None)
        if dest==b:
            enter[b,t//256]+=1
            open_trip[v]=(b,t)
    # A second pass groups samples by macro-edge directly. Entry and exit at a boundary need
    # consecutive mapped observations on a connecting road. Truncated trips remain censored.
    entry2=Counter();exit2=Counter();spans2={}
    starts,ends=runs(cars,edge)
    # Distinguish interior sampling jumps from real continuity. No interpolation.
    gaps=np.cumsum(np.r_[0, (edge[1:]==edge[:-1])&(cell[1:]!=cell[:-1])&
                           (order[cell[1:]]!=order[cell[:-1]]+1)])
    for i,j in zip(starts,ends):
        k=int(edge[i])
        if not k:continue
        v,t=int(cars['identity'][i]),int(cars['t'][i])
        start,finish=g.endpoint(k)
        good_in=(i>0 and cars['identity'][i-1]==v and cell[i]==k and cell[i-1]!=0 and g.cells[int(cell[i-1])][1]==start)
        good_out=(j<len(cars) and cars['identity'][j]==v and cell[j-1]==last[k] and cell[j]!=0 and g.cells[int(cell[j])][0]==finish)
        if good_in:entry2[k,t//256]+=1
        if good_out:
            exit2[k,int(cars['t'][j])//256]+=1
            if good_in and gaps[j-1]==gaps[i]:spans2[v,k,t]=int(cars['t'][j])-t
    err=lambda a,b: sum(abs(a.get(k,0)-b.get(k,0)) for k in a.keys()|b.keys())
    timing=err(spans,spans2)
    report.update(input_crossings=sum(enter.values()),output_crossings=sum(leave.values()),
                  measured_spans=len(spans),boundary_flow_l1=err(enter,entry2)+err(leave,exit2),
                  span_mismatch=len(spans.keys()^spans2.keys()),travel_time_l1=timing,
                  interior_skips=unknown,censored_after_entry=censored)
    check(not (report['boundary_flow_l1']+report['stop_cell_l1']+timing+report['span_mismatch']),'Dynamic projection error')
    write_csv(target/'flow.csv','edge bin_start entered mapped_entered exited mapped_exited',
              ((e,b*256,enter[e,b],entry2[e,b],leave[e,b],exit2[e,b]) for e,b in sorted(enter.keys()|leave.keys())))
    # Forecast only with completed first-half crossings. Preserve the error of the simple baseline.
    early=defaultdict(list)
    for (_,e,t),elapsed in spans.items():
        if t+elapsed<max_t//2:early[e].append(elapsed)
    predict={e:sum(v)/len(v) for e,v in early.items() if len(v)>=3}
    errors=[];tested=0
    for (_,e,t),elapsed in spans.items():
        if t<max_t//2:continue
        tested+=1
        if e in predict:errors.append(abs(elapsed-predict[e]))
    report.update(forecast_candidates=tested,forecast_count=len(errors),
                  forecast_mae_frames=round(float(np.mean(errors)),4) if errors else None,
                  forecast_p95_frames=round(float(np.quantile(errors,.95,method='higher')),4) if errors else None)
    write_csv(target/'journeys.csv','identity edge entered raw_frames mapped_frames prior_mean_frames',
              ((v,e,t,a,spans2[(v,e,t)],round(predict[e],3) if t>=max_t//2 and e in predict else '')
               for (v,e,t),a in sorted(spans.items())))
    return report
