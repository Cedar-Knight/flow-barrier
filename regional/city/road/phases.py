"""Rebuild both signal calendars from the stock graph and readback log."""
from collections import Counter,defaultdict
from audit import check,rows

def validate_phases(folder):
    if not (folder/'signals.txt').exists():
        check(not (folder/'junctions.csv').exists(),'Unexpected phase ledger')
        return None
    check((folder/'signals.txt').read_text().strip()=='one-approach-at-a-time','Unknown phase plan')
    end=int((folder/'survey.txt').read_text().splitlines()[1])
    chain,nodes=([int(k) for k in l.split()] for l in (folder/'street.txt').read_text().splitlines()[:2])
    check(len(nodes)==len(chain)+1 and nodes[0]!=nodes[-1],'Unexpected road chain')
    ends=[nodes[0],nodes[-1]]
    controlled=None
    arm=[chain[0],chain[-1]]
    incident=defaultdict(set)
    for r in rows(folder/'segments.csv'):
        for a in 'ab':incident[int(r[a])].add(int(r['segment']))
    log=(folder/'survey.log').read_text(encoding='utf8')
    for suffix in ('','-end'):
        graph={int(r['node']):r for r in rows(folder/('nodes'+suffix+'.csv'))}
        check(all(i in graph and graph[i]['lights'] in ('0','1') for i in ends),'Missing endpoint')
        active={k:n for k,n in enumerate(ends) if graph[n]['lights']=='1'}
        check(active and all(graph[n]['junction']=='1' for n in active.values()),'Original signals missing')
        if controlled is None:controlled=active
        else:check(controlled==active,'Changed endpoint signals')
    for side,node in enumerate(ends):
        if side not in controlled:
            check(log.count(f'Unsignalised end untouched {node}\n')==1 and f'Manual signal {node} ' not in log,
                  'Control on an unsignalised junction')
    orders={}
    for side,node in controlled.items():
        arms=incident[node]; link=arm[side]
        check(3<=len(arms)<=5 and link in arms,'Unexpected arms')
        order=sorted(arms-{link})
        order.insert(0 if bool(side)!=(folder/'reverse.txt').is_file() else len(order),link)
        orders[side]=order
        check(log.count(f'Manual signal {node} arms={len(order)} at=256')==1 and
              log.count(f'Released manual signal {node}\n')==1,'Signal acquisition or release')
    stats=[Counter(),Counter()]
    seen=set()
    for raw in rows(folder/'junctions.csv'):
        r={k:int(v) for k,v in raw.items()}
        t=r['tick'];side=r['side'];s=r['arm'];node=r['node']
        check(256<=t<=end and side in controlled and node==controlled[side],'Signal scope')
        order=orders[side];n=len(order);cycle=416*n+256
        check((t,node,s) not in seen and s in order and r['degree']==n and
              r['approach']==arm[side] and r['order']==order.index(s) and r['cycle']==cycle,'Duplicate or wrong arm')
        seen.add((t,node,s))
        slot=(t-256)%cycle
        allowed=order[slot//416] if slot<416*n and slot%416>=96 else 0
        ped=int(slot>=416*n+96)
        check(r['permitted']==allowed and r['vehicles']==int(s==allowed) and
              r['pedestrians'] in (-1,ped) and r['heads']>0 and r['changed'] in (0,1),'Signal conflict or calendar error')
        check(t%8==0 or r['changed']==1,'Unexpected extra sample')
        info=stats[side]
        info['records']+=1
        info['changes']+=r['changed']
        info['no_pedestrian_head']+=int(r['pedestrians']==-1)
        if t%8==0:
            info['vehicle_green_arm_samples']+=r['vehicles']
            if s==arm[side]:
                info['through_approach_greens']+=r['vehicles']
                info['all_red_samples']+=int(allowed==0 and ped==0)
                info['walk_phase_samples']+=ped
    for side,node in controlled.items():
        for t in range(256,end+1,8):
            check(all((t,node,s) in seen for s in orders[side]),f'Missing signal readback at {t}')
    return [dict(node=node,order=orders[side],cycle_ticks=len(orders[side])*416+256,
                complete_cycles=(end-256)//(len(orders[side])*416+256),
                clean_release=True,**stats[side]) for side,node in controlled.items()]
