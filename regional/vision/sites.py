"""Pick median stations from the earlier, independent network survey."""
from collections import defaultdict
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'graph'))
from records import rows,read_vehicles,write_csv,check

CITIES={'fix':'Fix the Traffic','ferry':'Ferry Empire','garden':'City of Gardens',
        'crew':'Clean Up Crew','dam':'By The Dam'}


def candidates(key):
    d=ROOT/'data'/key
    road={int(q['segment']):q for q in rows(d/'segments.csv')}
    nodes={int(q['node']):q for q in rows(d/'nodes.csv')}
    stations=defaultdict(list)
    for r in rows(d/'lanes.csv'):
        if int(r['passenger']):stations[int(r['segment'])].append(r)
    # Independent selection sample from the survey. Discard identity after
    # counting distinct passages at each direction. No future image data.
    traffic=read_vehicles(d)
    x=traffic[traffic['t']<4096]
    code=x['segment'].astype(np.int32)*256+x['slot']
    ids,n=np.unique(code.astype(np.int64)*2**32+x['identity'],return_counts=True)
    passages=np.bincount((ids//2**32).astype(int))
    slow=np.bincount(code[x['v100']<10])
    def count(field,seg,lane):
        h=seg*256+int(lane['slot'])
        return int(field[h]) if h<len(field) else 0
    ranking=[]
    for k,group in stations.items():
        r=road[k]
        a=int(r['a']);b=int(r['b'])
        if int(r['restricted']) or 'Tunnel' in r['road']:continue
        def xy(node):return np.array([float(nodes[node][j]) for j in 'xyz'])
        u=xy(a);v=xy(b)
        delta=v-u
        length=np.linalg.norm(delta)
        if length<58 or abs(delta[1])>.07*length:continue
        if len(group) not in (4,6):continue
        toward=[z for z in group if int(z['a'])==a]
        away=[z for z in group if int(z['a'])==b]
        if len(toward)!=len(away):continue
        d1=np.array([float(r['a'+j]) for j in 'xyz'])
        d2=-np.array([float(r['b'+j]) for j in 'xyz'])
        if min(d1@delta,d2@delta)/length<.995:continue
        qs=[sum(count(passages,k,t) for t in side) for side in [toward,away]]
        idle=[sum(count(slow,k,t) for t in side) for side in [toward,away]]
        pts=np.array([[[float(z[c+j]) for j in 'xyz'] for c in 'pqrs'] for z in group])
        for j,t in enumerate(group):
            if int(t['a'])==b:pts[j]=pts[j,::-1].copy()
        x0=pts[:,0].mean(0);x1=pts[:,3].mean(0)
        vec=x1-x0
        usable=np.linalg.norm(vec)
        if usable<46:continue
        vec/=usable
        right=np.cross([0,1,0],vec);right/=np.linalg.norm(right)
        lanes=(pts[:,0]-x0)@right
        dif=np.where([int(z['a'])==a for z in group],1,-1)
        if not np.all(lanes*dif>0):continue
        lights=int(nodes[b]['lights'])
        # Facing along the stored segment is independent of which way is busy.
        score=2*min(qs)+.6*sum(qs)+min(sum(idle)/60,15)+2*lights
        ranking.append((k,r['road'],len(group),round(score,2),*qs,*idle,lights,round(usable,2),
                        *[round(float(z),6) for z in np.r_[x0,vec]],
                        round(float(abs(lanes).min()),2),round(float(abs(lanes).max()),2)))
    return sorted(ranking,key=lambda r:(-r[3],r[0]))


if __name__=='__main__':
    for c in CITIES:
        ranked=candidates(c)
        print(c,len(ranked),*[e[:10] for e in ranked[:4]],sep='\n')
        write_csv(ROOT/'vision/sites'/(c+'.csv'),
             'segment road lanes value forward reverse delay_f delay_r lights extent x y z dx dy dz inner outer',ranked)
