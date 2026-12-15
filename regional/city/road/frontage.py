"""Audit borrowed-lane origins, endpoints, and the native engine's position query."""
from collections import defaultdict
import csv

def rows(file):
    with file.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)

def query_audit(folder):
    present=(folder/'curb.txt').is_file()
    through=(folder/'through.txt').is_file()
    if present and not through:raise ValueError('Curb filter without through-only template')
    if not (folder/'access.csv').is_file():
        if present or through:raise ValueError('Missing access evidence')
        return None
    table=defaultdict(list)
    for r in rows(folder/'access.csv'):
        table[int(r['tick']),int(r['state']),int(r['require'])].append(r)
    strip=list(rows(folder/'strip.csv'))
    probes={(r['segment'],r['slot'],str(i),str(k)) for r in strip for i in (4,8,12) for k in range(-20,21,4)}
    phases={(int(r['tick']),int(r['state'])) for r in rows(folder/'routes.csv')}
    if set(table)!={(t,s,n) for t,s in phases for n in (0,1)} or not phases:
        raise ValueError('Missing phase or class of access probe')
    summaries=[]
    for (t,state,need),q in sorted(table.items()):
        configured=not (state==3 and through)
        if any((r['allow']=='1')!=configured for r in q):raise ValueError('Loan template connectability')
        addresses={(r['segment'],r['slot'],r['sample'],r['lateral']) for r in q}
        if len(addresses)!=len(q) or probes!=addresses:
            raise ValueError('Missing access probe')
        if not any(r['ok']=='1' for r in q):raise ValueError('No accessible lane')
        hits=sum(r['ok']=='1' and r['slot'] in (r['index_a'],r['index_b']) for r in q)
        if not configured and (present or need) and hits:raise ValueError('Through lane selected as endpoint')
        summaries.append(dict(tick=t,state=state,require=need,allow=int(configured),probes=len(q),returned=sum(r['ok']=='1' for r in q),
                              matched=hits))
    result=dict(through_template=through,enforce_lookup=present,probes=summaries)
    if present:
        log,=rows(folder/'frontage.csv')
        result['runtime']={k:int(v) for k,v in log.items()}
        if (result['runtime']['probe']!=sum(r['probes'] for r in summaries if r['state']==3) or
            not 0<=result['runtime']['required']<=result['runtime']['lookups']):
            raise ValueError('Endpoint probe did not invoke the scoped rule')
    if (folder/'separate.txt').is_file():
        result['transfers']=edge_audit(folder,strip,phases)
    return result

def edge_audit(folder,strip,phases):
    if (folder/'separate.txt').read_text().strip()!='exclude-sidewalk-transfer':
        raise ValueError('Unknown transfer filter')
    log,=rows(folder/'walks.csv')
    values={k:int(v) for k,v in log.items()}
    masks={int(r['segment']):int(r['slot']) for r in strip}
    base={};total=0
    for r in rows(folder/'edges.csv'):
        t,s,seg,k,pick,ok,i,lane=map(int,(r[key] for key in ('tick','state','segment','slot','selected','ok','index','id')))
        key=t,s,seg,k
        if key in base or pick!=int(masks[seg]==k) or ok not in (0,1):
            raise ValueError('Bad transfer probe')
        if s==3 and pick:
            total+=1
            if ok or lane or i!=-1:raise ValueError('Borrowed lane permits a pedestrian edge')
        elif not ok or lane<1 or i<0:raise ValueError('A normal sidewalk link is unavailable')
        base[key]=(i,lane)
    first=min(t for t,s in phases if s==0)
    reference={(seg,k):val for (t,s,seg,k),val in base.items() if t==first and s==0}
    if any(sum(key[0]==seg for key in reference)!=4 for seg in masks):
        raise ValueError('Cross section mismatch')
    expected={(t,s,seg,k):(-1,0) if s==3 and k==masks[seg] else x
              for t,s in phases for (seg,k),x in reference.items()}
    if expected!=base or total!=values['probes'] or min(values.values())<0:
        raise ValueError('Changed control edges or missing transfer probes')
    return dict(denials=values,checks=len(base),unaffected=len(base)-total)

def local_endpoints(folder,control,chosen,coords):
    """Use sight-independent lifetime endpoints. Never fill gaps as arrivals.

    A lifetime begins or ends on the assigned slot if its first/last available
    eight-tick sample names the slot. Count events at least 8 m from the ends
    of the full chain separately. A newly spawned car waiting at a curb can
    be many metres from its assigned centreline.
    """
    begin={int(r['identity']):int(r['tick']) for r in rows(folder/'life.csv') if r['kind']=='enter'}
    terminal={int(r['identity']):r for r in rows(folder/'terminals.csv')}
    total=sum(value[3] for value in coords.values())
    out=[]
    for (t,v),r in chosen.items():
        if not control['opened']<t<=control['opened']+control['hold']:continue
        ident=int(r['identity'])
        end=terminal.get(ident)
        start=begin[ident]
        born=0<=t-start<8
        lost=end is not None and end['status']!='present' and 0<=int(end['last_tick'])-t<8
        if not (born or lost):continue
        prefix,a,direction,length,slot,lane=coords[int(r['segment'])]
        dx=int(r['x10'])/10-a[0];dz=int(r['z10'])/10-a[1]
        station=float(prefix+dx*direction[0]+dz*direction[1])
        offset=float(dx*direction[1]-dz*direction[0])
        for applies,event in ((born,'enter'),(lost,'exit')):
            if not applies:continue
            out.append(dict(tick=t,identity=ident,vehicle=v,event=event,segment=int(r['segment']),lane=lane,
                status='observed' if event=='enter' else end['status'],first_tick=start,
                at_m=round(station,2),offset_m=round(offset,2),interior=int(8<station<total-8)))
    return out
