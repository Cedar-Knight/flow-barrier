"""Anonymous counting experiments on the five unmodified cities. Scores use the last half."""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np

from corridor import HERE,Graph,angle,routing
from check import CITIES
from records import read_vehicles,write_csv,check
from flows import decode,sort_cars
from pipeline import Pipe,Readout

SPAN=128
STEPS=64
WARM=STEPS//2


def aggregate(g):
    # Only the sensor emulator sees position updates and slot generations.
    # For each gate, count confirmed crossings in (t, t+128]. Track no interpolated car.
    a=sort_cars(read_vehicles(g.folder))
    _,cell=decode(g,a)
    t=a['t'].astype(int)
    check(t.max()==STEPS*SPAN,'Duration differs')
    key={k:i+1 for i,k in enumerate(sorted(g.cells))}
    remap=np.zeros(max(g.cells)+1,np.int32)
    origin=np.zeros(len(key)+1,int);target=np.zeros_like(origin)
    for k,i in key.items():
        remap[k]=i;origin[i],target[i]=g.cells[k]
    c=remap[cell]
    adjacent=(a['identity'][1:]==a['identity'][:-1])&(t[1:]==t[:-1]+8)
    known=(c[1:]>0)&(c[:-1]>0)&(c[1:]!=c[:-1])
    p=np.flatnonzero(adjacent&known&(target[c[:-1]]==origin[c[1:]]))
    old,new=c[p],c[p+1]
    bins=(t[p+1]-1)//SPAN
    n=len(key)+1
    def field(k,time,weights=None,columns=STEPS):
        return np.bincount(k*columns+time,weights=weights,minlength=n*columns).reshape(n,columns)
    inbound=field(new,bins)
    outbound=field(old,bins)
    at_border=(t%SPAN)==0
    stock=field(c[at_border],t[at_border]//SPAN,columns=STEPS+1)
    move=(a['v100']>=10)&(t>0)&(c>0)
    time=(t[move]-1)//SPAN
    readings=field(c[move],time)
    speed=field(c[move],time,a['v100'][move]/100.)/np.maximum(1,readings)
    rng=np.random.default_rng(7241)
    seen=rng.random(len(new))>=.05
    drift=field(new[seen],bins[seen])
    # An internal turn does not contribute to either source or sink.
    turns=defaultdict(lambda:np.zeros(STEPS,int))
    for k,h,b in zip(old,new,bins):turns[int(k),int(h)][b]+=1
    return key,inbound,outbound,stock,speed,drift,turns


def segments(g):
    # Structural rule, independent of drivers. Include straight chains and pairs
    # connected by the straightest ordinary continuation at a branch junction.
    links=routing(g)
    for start,chain in sorted(g.edges.items()):
        if len(chain)>=2:yield 'chain',chain,None
        u=chain[-1]
        eligible=[v for v in sorted(links[u]) if v in g.edges and angle(g,u,v)>.55]
        node=g.cells[u][1]
        if len(g.ends[node])<3 or not eligible:continue
        v=max(eligible,key=lambda x:(angle(g,u,x),-x))
        other=g.edges[v]
        if len({k//2 for k in chain+other})!=len(chain)+len(other):continue
        yield 'junction',chain+other,len(chain)


FIELDS=('city kind first last count sites rule miss_requested missed warm_crossings '
        'eval_steps stock_sum stock_l1 stock_squared final_drift abs_drift '
        'measured_exit exit_l1 net_source_abs side_in side_out uncertain_balance').split()


def audit(city):
    g=Graph(HERE/'data'/city)
    key,entries,leaves,stock,speed,drift,turns=aggregate(g)
    capacity={k:sum(g.lanes[i].space for i in g.bucket[k]) for k in g.cells}
    results=[]
    for kind,path,j in segments(g):
        u,v=key[path[0]],key[path[-1]]
        warm=int(entries[u,:WARM].sum())
        if warm<3:continue
        cap=sum(capacity[k] for k in path)
        length=sum(g.segs[k//2].length for k in path)
        observed=stock[[key[k] for k in path]].sum(axis=0)
        side_in=side_out=np.zeros(STEPS,int)
        if j is not None:
            a,b=key[path[j-1]],key[path[j]]
            through=turns[a,b]
            side_in=entries[b]-through
            side_out=leaves[a]-through
            check(min(side_in.min(),side_out.min())>=0,'Junction accounting')
        residual=np.diff(observed)-entries[u]-side_in+leaves[v]+side_out
        rules=['inlet','ends','anchored']
        if j is not None:rules+=['junction','junction_anchor']
        for source,miss in ((entries[u],0),(drift[u],5)):
            for label in rules:
                side=label.startswith('junction')
                correct=label in ('anchored','junction_anchor')
                ends=label!='inlet'
                model=Pipe(SPAN,length,cap,capacity[path[0]],capacity[path[-1]],correct,int(stock[u,0]))
                residuals=[]
                exit_l1=0.
                for h in range(STEPS):
                    partial=Readout(float(source[h]),float(stock[u,h+1]),float(speed[u,h]),
                        float(leaves[v,h]) if ends else None,float(stock[v,h+1]) if correct else None,
                        float(side_in[h]) if side else None,float(side_out[h]) if side else None)
                    predicted,output=model.push(partial)
                    if h>=WARM:
                        residuals.append(predicted-observed[h+1])
                        exit_l1+=abs(output-leaves[v,h])
                d=np.asarray(residuals)
                rnd=lambda x:round(float(x),6)
                results.append([city,kind,path[0],path[-1],len(path),1+ends+side,label,miss,
                    int((entries[u]-source).sum()),warm,STEPS-WARM,int(observed[WARM+1:].sum()),
                    rnd(np.abs(d).sum()),rnd((d*d).sum()),rnd(d[-1]),rnd(abs(d[-1])),
                    int(leaves[v,WARM:].sum()),rnd(exit_l1) if not ends else '',
                    int(np.abs(side_in[WARM:]-side_out[WARM:]).sum()),int(side_in[WARM:].sum()),
                    int(side_out[WARM:].sum()),int(np.abs(residual[WARM:]).sum())])
    print(city,len(results),'pipe tests',flush=True)
    check(len(results)>0,'No observable roads')
    return results


def run(out,workers):
    out.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        rows=[item for job in pool.map(audit,CITIES) for item in job]
    write_csv(out/'sections.csv',FIELDS,rows)
    groups=defaultdict(list)
    for values in rows:
        r=dict(zip(FIELDS,values))
        check(len(values)==len(FIELDS),'Schema mismatch')
        for city in (r['city'],'all'):
            groups[city,r['kind'],r['rule'],r['miss_requested']].append(r)
    summary=[]
    for (city,kind,rule,miss),sample in sorted(groups.items()):
        total=lambda k:sum(r[k] for r in sample)
        n=total('eval_steps')
        summary.append([city,kind,rule,miss,len(sample),n,round(total('stock_sum')/n,4),
                        round(total('stock_l1')/n,4),round((total('stock_squared')/n)**.5,4),
                        round(total('abs_drift')/len(sample),4),
                        round(total('exit_l1')/n,4) if rule=='inlet' else '',
                        round(total('net_source_abs')/n,4),round(total('uncertain_balance')/n,4)])
    write_csv(out/'native.csv','city kind rule miss_pct sections windows mean_stock stock_mae stock_rmse abs_final_error predicted_exit_mae net_side_abs residual_balance',summary)
    for r in summary:
        if r[0]=='all':print(' '.join(map(str,r)))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--output',type=Path,default=HERE/'results'/'sensing')
    ap.add_argument('--workers',type=int,default=3)
    opt=ap.parse_args()
    run(opt.output,opt.workers)
