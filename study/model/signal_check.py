"""Choose fixed signal splits on five seeds and evaluate matched lane policies on twenty new ones."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import statistics as st

GRID = tuple(range(14,29,2))
TRAIN = tuple(range(381,386))
EVAL = tuple(range(401,421))
POLICIES = ('fixed','region')


def choose(rows):
    def summary(green, policy):
        sample = [r for r in rows if int(r['side_green'])==green and r['rule']==policy]
        if sorted(int(r['seed']) for r in sample) != list(TRAIN):
            raise ValueError('Incorrect training seeds')
        return tuple(st.mean(float(r[k]) for r in sample) for k in ('total_s','R_p95','C_p95'))
    _,r0,c0=summary(14,'fixed')
    result={}
    for policy in POLICIES:
        eligible=[]
        for green in GRID:
            total,r,c=summary(green,policy)
            if r <= 1.1*r0 and c <= 1.1*c0:
                eligible.append((total,green))
        result[policy]=min(eligible)[1]
    return result


def init(nets):
    global NETWORKS
    NETWORKS = nets


def run(key):
    import region
    green,seed=key
    rows = region.simulate(('side',seed),rules=POLICIES,network=NETWORKS[green])
    return [dict(side_green=green,**row) for row in rows]


def batch(folder,tag,greens,seeds,workers):
    import region
    networks = {g:region.make_net(g) for g in greens}
    jobs = [(g,s) for g in greens for s in seeds]
    data=[]
    with (folder/f'signal-{tag}.csv').open('x',encoding='utf8',newline='') as f, ProcessPoolExecutor(
            max_workers=workers,initializer=init,initargs=(networks,)) as pool:
        for i,rows in enumerate(pool.map(run,jobs)):
            if not i:
                out=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
                out.writeheader()
            out.writerows(rows)
            data.extend(rows)
            f.flush()
            if not (i+1)%len(seeds):
                print(tag,rows[0]['side_green'],len(data),'runs',flush=True)
    return data


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('--workers',type=int,default=3)
    args=ap.parse_args()
    args.folder.mkdir(exist_ok=True,parents=True)
    train=batch(args.folder,'train',GRID,TRAIN,args.workers)
    selected=choose(train)
    print('Chosen side green in seconds',selected,flush=True)
    batch(args.folder,'eval',sorted({14,*selected.values()}),EVAL,args.workers)
