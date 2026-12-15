"""Read-only approach diagnostics for junction 24701 on the westbound layout.

The events are consecutive assigned slots in the eight-tick survey. They need
not precede the front bumper physically crossing the node. Only the separate
through audit can qualify a completed crossing.
"""
import argparse
import json
import numpy as np
from prove import EVID,RUNS,check,digest,rows,rows_out,read_vehicles

APPROACH=20472
IN=2739
INNER=43794
OUTER=136221
BORROWED=65336

def edges(cars,start,stop):
    # Restrict the sort to the two arms. Gaps or lifetimes never bridge.
    chosen=(cars['t']>=start-8)&(cars['t']<=stop)&np.isin(cars['segment'],[APPROACH,IN])
    subset=cars[chosen]
    seq=subset[np.lexsort((subset['t'],subset['identity']))]
    a,b=seq[:-1],seq[1:]
    ok=((a['segment']==APPROACH)&(b['segment']==IN)&(a['identity']==b['identity'])&
        (b['t']==a['t'].astype('int64')+8)&(b['t']>start)&np.isin(a['slot'],[3,5]))
    return list(zip(a[ok],b[ok]))

def study(name):
    folder=RUNS/name
    out=EVID/'street'/name
    cfg=json.loads((out/'account.json').read_text())
    audit=json.loads((out/'audit.json').read_text())
    check(cfg['completed'] and cfg['opened'] and cfg['reverse'] and cfg['site']=='2739 35006 5620 35778','Unexpected orientation')
    for f in ('lanes-borrowed.csv','turns-borrowed.csv','cars.bin','life.csv','fleet.csv','actions.csv'):
        check(digest(folder/f)==audit['files'][f],'Modified entry source '+f)
    lanes={(int(r['segment']),int(r['slot'])):int(r['id']) for r in rows(folder/'lanes-borrowed.csv')}
    check((lanes[APPROACH,3],lanes[APPROACH,5],lanes[IN,6])==(OUTER,INNER,BORROWED),'Approach geometry')
    turns={(int(r['lane']),int(r['target'])):r['type'] for r in rows(folder/'turns-borrowed.csv') if int(r['node'])==24701}
    actions={r['action']:int(r['tick']) for r in rows(folder/'actions.csv')}
    start=actions['OPEN']
    stop=actions.get('ASK_RETURN',cfg['planned'])
    end=actions.get('RETURN_WITHDRAW',cfg['planned'])
    check(start<stop<=end and end<=cfg['planned'],'Borrowing interval')
    cars=read_vehicles(folder)
    found=edges(cars,start,end)
    identities={int(v['identity']) for _,v in found}
    first={}
    relevant=cars[np.isin(cars['identity'],list(identities))&(cars['t']<=end)]
    for v in relevant:
        key=int(v['identity']),int(v['path'])
        first[key]=min(first.get(key,1<<30),int(v['t']))
    lives={int(r['identity']):r for r in rows(folder/'life.csv') if r['kind']=='enter'}
    models={int(r['id']):r['name'] for r in rows(folder/'fleet.csv')}
    through={int(r['identity']):r for r in rows(out/'vehicles.csv') if r['phase']=='borrowed' and int(r['linked'])}
    detail=[]
    for a,b in found:
        ident=int(a['identity'])
        check(ident and a['vehicle']==b['vehicle'] and int(a['vehicle'])==int(lives[ident]['id']),'Lane event lifetime')
        tick=int(b['t']);path=int(a['path'])
        left=lanes[APPROACH,int(a['slot'])];right=lanes[IN,int(b['slot'])]
        active=tick<=stop
        connected=turns.get((left,right),'none') if active else 'draining'
        item=through.get(ident)
        linked=bool(item and right==BORROWED and int(item['entry_lane'])==left and
                    int(item['first'])-448<=tick<=int(item['last']))
        detail.append(dict(run=name,phase='open' if active else 'drain',tick=tick,identity=ident,
                    vehicle=int(a['vehicle']),model=models[int(lives[ident]['model'])],
                    source=left,target=right,path=path,first_path_tick=first[ident,path],
                    unbroken=int(path>0 and path==int(b['path'])),observed_turn=connected,
                    first_after_open=int(path>0 and first[ident,path]>start),
                    loan=int(right==BORROWED),linked=int(linked)))
    summary=[]
    for label,span in [('open',stop-start),('drain',end-stop)]:
        data=[d for d in detail if d['phase']==label]
        inner=[x for x in data if x['source']==INNER]
        summary.append(dict(run=name,phase=label,ticks=span,inlet=cfg.get('west_inlet',0),channel=cfg.get('channel',0),
               observed=len(data),inner=len(inner),outer=len(data)-len(inner),
               first_after_open_inner=sum(x['first_after_open'] for x in inner),
               inner_loan=sum(x['loan'] for x in inner),outer_loan=sum(x['loan'] for x in data if x['source']==OUTER),
               missing_turn=sum(x['observed_turn']=='none' for x in data),linked_on_entry=sum(x['linked'] for x in data)))
    return summary,detail

def run(labels):
    totals=[];traffic=[]
    for name in labels:
        check(name.isalnum(),'Unexpected path')
        a,b=study(name)
        totals.extend(a);traffic.extend(b)
        for x in a:print(name,x['phase'],x['observed'],x['inner'],x['inner_loan'],x['outer_loan'],x['linked_on_entry'])
    rows_out(EVID/'street'/'west_entries.csv',totals)
    rows_out(EVID/'street'/'west_traffic.csv',traffic)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('names',nargs='+')
    run(p.parse_args().names)
