"""An additional finite occupancy sample on long unbranched chains.

A position here is one physical road cell. Both boundary sites are compulsory.
Placement uses travel distance and nominal storage only. These are virtual point
experiments, not photographs and not a mapping from cameras to lane coverage.
"""
import argparse
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict
import numpy as np

from corridor import HERE,Graph
from native import CITIES,aggregate,SPAN,WARM,STEPS
from records import write_csv,check


def order(x,weight):
    # Facility location with squared access distance and diminishing marginal gains.
    selected=[0,len(x)-1]
    loss=np.square(x[:,None]-x[None,:])
    near=np.min(loss[:,selected],axis=1)
    for _ in range(len(x)-2):
        gains=weight@np.maximum(0,near[:,None]-loss)
        gains[selected]=-1.
        k=int(np.argmax(gains))
        selected.append(k)
        near=np.minimum(near,loss[:,k])
    return selected


def measure(x,cap,places,count):
    # Piecewise-linear interpolation of occupancy along the road, integrated with
    # original storage weights. The measurement callback can read installed sites only.
    seq=sorted(places)
    supports=x[seq]
    values=np.vstack([count(i)/cap[i] for i in seq])
    coeff=np.array([np.interp(x,supports,row)@cap for row in np.eye(len(seq))])
    return coeff@values


def run_one(city):
    graph=Graph(HERE/'data'/city)
    key,entries,_,stock,*_=aggregate(graph)
    data=[]
    for first,path in sorted(graph.edges.items()):
        n=len(path)
        if n<10 or entries[key[first],:WARM].sum()<3:continue
        space=np.array([sum(graph.lanes[i].space for i in graph.bucket[k]) for k in path],float)
        size=np.array([graph.segs[k//2].length for k in path])
        x=np.cumsum(size)-.5*size
        sample=lambda p:stock[key[path[p]],WARM+1:]
        topology=order(x,space)
        check(sorted(topology)==list(range(n)),'Invalid rank')
        candidates=[('ends',0,topology[:2]),('dense',0,topology)]
        for budget,b in (('three',3),('five',5),('fifth',max(2,n//5))):
            candidates.append((budget+'_topo',0,topology[:b]))
            for seed in range(401,413):
                rng=np.random.default_rng(seed*65537+first)
                candidates.append((budget+'_random',seed,[0,n-1,*rng.permutation(np.arange(1,n-1))[:b-2]]))
        # Independent comparison. Do not use truth for position choice.
        true=stock[[key[k] for k in path],WARM+1:].sum(axis=0)
        for method,seed,selection in candidates:
            allowed=set(selection)
            def read(k):
                check(k in allowed,'Unobserved cell')
                return sample(k)
            estimated=measure(x,space,selection,read)
            loss=np.abs(estimated-true)
            if method=='dense':check(loss.max()<1e-7,'Dense reference')
            data.append([city,first,round(float(sum(size)),2),n,method,seed,len(selection),
                         ' '.join(str(path[p]) for p in selection),len(true),int(true.sum()),
                         round(float(loss.sum()),5),round(float((loss/space.sum()).sum()),7)])
    print(city,len(data),'estimates',flush=True)
    return data


def run(out,workers):
    with ProcessPoolExecutor(max_workers=workers) as pool:
        data=[r for job in pool.map(run_one,CITIES) for r in job]
    write_csv(out/'placement.csv','city chain length cells method seed sites positions windows stock_sum stock_l1 fill_l1',data)
    groups=defaultdict(list)
    for r in data:
        for city in ('all',r[0]):groups[city,r[4]].append(r)
    def summary():
        for (city,method),items in sorted(groups.items()):
            n=12 if method.endswith('_random') else 1
            total=lambda k:sum(r[k] for r in items)
            check(len(items)%n==0,'Incomplete replicates')
            yield [city,method,len(items)//n,n,total(3)//n,total(6)//n,round(total(6)/total(3),4),
                   total(8)//n,round(total(9)/total(8),4),round(total(10)/total(8),4),round(total(11)/total(8),6)]
    rows=list(summary())
    write_csv(out/'placements.csv','city method chains seeds cells sites ratio windows mean_stock stock_mae fill_mae',rows)
    for r in rows:
        if r[0]=='all':print(' '.join(map(str,r)))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--output',type=Path,default=HERE/'results'/'sensing')
    ap.add_argument('--workers',type=int,default=3)
    a=ap.parse_args()
    run(a.output,a.workers)
