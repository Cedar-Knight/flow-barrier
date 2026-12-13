"""Repeat the junction runs, keep timing events and check each published result independently."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path

from game_audit import ROOT, require
import plans
import region
import signal_check as signal

ARCHIVE=ROOT/'study/data/junction'
HEAD=('side_green','seed','policy','vehicle','request_s','depart_s','arrive_s')


def groups():
    published=list(plans.read(ROOT/'study/results/region.csv'))
    for scene in region.SCENES:
        rows=[r for r in published if r['scene']==scene]
        yield scene,scene,region.RULES,[(14,k) for k in range(301,321)],rows
    train=list(plans.read(ROOT/'study/results/signal-train.csv'))
    chosen=sorted({14,*signal.choose(train).values()})
    for name,greens,seeds in [('signal-train',signal.GRID,signal.TRAIN),('signal-eval',chosen,signal.EVAL)]:
        yield name,'side',signal.POLICIES,[(g,k) for g in greens for k in seeds],list(
            plans.read(ROOT/f'study/results/{name}.csv'))


def rerun(job):
    scene,rules,green,seed=job
    ledger=[]
    rows=region.simulate((scene,seed),rules=rules,network=signal.NETWORKS[green],ledger=ledger)
    return green,rows,ledger


def collect(folder,workers):
    folder.mkdir(exist_ok=False,parents=True)
    networks={g:region.make_net(g) for g in signal.GRID}
    with ProcessPoolExecutor(max_workers=workers,initializer=signal.init,initargs=(networks,)) as pool:
        for name,scene,rules,keys,expected in groups():
            jobs=[(scene,rules,g,k) for g,k in keys]
            require(len(expected)==len(rules)*len(keys),'Run coverage')
            n=0
            with (folder/f'{name}.csv').open('x',encoding='ascii',newline='') as f:
                writer=csv.writer(f,lineterminator='\n')
                writer.writerow(HEAD)
                for green,rows,ledger in pool.map(rerun,jobs):
                    for row in rows:
                        if name.startswith('signal-'):
                            row=dict(side_green=green,**row)
                        match={k:str(v) for k,v in row.items()}
                        if expected[n]!=match:
                            diff=[k for k in match if expected[n].get(k)!=match[k]]
                            raise ValueError(f'Rerun changed {name} {n} {diff}')
                        n+=1
                    writer.writerows((green,)+line for line in ledger)
                    if n%20==0:
                        print(name,n,'exact rows',flush=True)
                require(n==len(expected),'Missing rerun')


def verify(folder=ARCHIVE):
    result={}
    for name,scene,rules,keys,expected in groups():
        count=runs=0
        with (folder/f'{name}.csv').open(encoding='ascii',newline='') as f:
            ledger=csv.reader(f)
            require(tuple(next(ledger))==HEAD,'Ledger columns')
            for green,seed in keys:
                demands=region.traffic(scene,seed)
                for policy in rules:
                    ref=expected[runs]
                    require((int(ref.get('side_green',14)),int(ref['seed']),ref['rule'])==(green,seed,policy),
                            'Run ID mismatch')
                    duration={d:[] for d in 'ARC'}
                    wait=dict.fromkeys('ARC',0.)
                    for tick,_,vid in demands:
                        row=next(ledger)
                        require(len(row)==7 and (int(row[0]),int(row[1]),row[2],row[3])==(green,seed,policy,vid),
                                'Trip identity')
                        start,entered,finish=map(float,row[4:])
                        require(tick*0.5==start<=entered<finish<=3180 and
                                (entered*2).is_integer() and (finish*2).is_integer(),'Trip time error')
                        d=vid[0]
                        wait[d]+=entered-start
                        duration[d].append(finish-start)
                    def tail(v):
                        return sorted(v)[(len(v)*95-1)//100]
                    total=0
                    for d,values in duration.items():
                        total+=sum(values)
                        measured=(len(values),sum(values),wait[d],tail(values))
                        target=tuple(float(ref[d+suffix]) for suffix in ('_n','_s','_entry_s','_p95'))
                        require(measured==target,f'Route ledger mismatch {name} {seed} {policy} {d}')
                    require(total==float(ref['total_s']) and len(demands)==int(ref['arrived']) and
                            tail(sum(duration.values(),[]))==float(ref['p95_s']),'Trip totals')
                    runs+=1
                    count+=len(demands)
            require(next(ledger,None) is None and runs==len(expected), 'Extra or incomplete events')
        result[name]=dict(trips=count,runs=runs)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',type=Path)
    parser.add_argument('--workers',type=int,default=3)
    args=parser.parse_args()
    if args.run:
        collect(args.run,args.workers)
    print(verify(args.run or ARCHIVE))
