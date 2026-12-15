"""Pre-screen continuous 2+2 roads on the old survey. Never send vehicle data to the live policy."""
from pathlib import Path
from collections import defaultdict
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'graph'))
from records import rows,read_vehicles,check,write_csv
from roadnet import Graph,graph_id

SOURCE=HERE.parent/'data'/'fix'

def chains(g):
    """Group for site proposals only. All turns remain in the underlying routing graph."""
    ok={s.id for s in g.segs.values() if s.road.startswith('Medium Road') and not s.restricted and
        all(len(g.bucket[s.id*2+i])==2 and all(g.lanes[j].passenger for j in g.bucket[s.id*2+i]) for i in (0,1))}
    def join(n):
        x=g.nodes[n]
        return not (x.lights or x.special or x.junction) and len(g.ends[n])==2 and g.ends[n]<=ok and len({g.segs[s].road for s in g.ends[n]})==1
    done=set()
    for start in sorted(ok):
        if start in done:continue
        s=g.segs[start]
        nodes=sorted(n for n in (s.a,s.b) if not join(n))
        if not nodes:continue
        nn=[nodes[0]];ss=[];k=start
        while True:
            check(k not in done,'Repeated street segment')
            done.add(k)
            ss.append(k)
            s=g.segs[k]
            n=s.b if s.a==nn[-1] else s.a
            nn.append(n)
            if not join(n):break
            k,=g.ends[n]-{k}
        if len(ss)>=2 and nn[0]!=nn[-1]:yield ss,nn

def city_index(g,save):
    # The current path slot can be absent while a vehicle is loading. Keep it unresolved.
    lookup=np.full((max(g.segs)+1,256),-1,dtype=np.int32)
    for (s,j),lane in g.by_slot.items():lookup[s,j]=g.by_id[lane]
    cars=read_vehicles(save)
    keys=lookup[cars['segment'],cars['slot']]
    by=defaultdict(list)
    order=np.argsort(keys,kind='stable')
    for group in np.split(order,np.flatnonzero(np.diff(keys[order]))+1):
        if len(group):by[int(keys[group[0]])]=group
    return cars,by

def proposals(save=SOURCE):
    g=Graph(save)
    cars,idx=city_index(g,save)
    first=np.full(int(cars['identity'].max())+1,0,dtype=int)
    for r in rows(save/'life.csv'):
        if r['kind']=='enter':first[int(r['identity'])]=int(r['tick'])
    def side(ss,nodes):
        kk=[graph_id(g.segs[s],n) for s,n in zip(ss,nodes)]
        i=np.concatenate([np.asarray(idx[k],dtype=int) for k in kk])
        people=set(cars['identity'][i])
        both=set(cars['identity'][idx[kk[0]]]) & set(cars['identity'][idx[kk[-1]]])
        fresh=sum(first[h]>=1024 for h in both)
        # Downstream availability is descriptive. A low speed may also be a red light.
        legs={g.by_id[t.target] for t in g.via[nodes[-1]] if g.by_id[t.source]==kk[-1]
              and t.kind=='Default' and t.target and t.target in g.by_id and g.by_id[t.target]//2!=ss[-1]}
        nextrows=np.array([j for k in legs for j in idx[k]],dtype=int)
        down=np.mean(cars['v100'][nextrows]<10) if len(nextrows) else 1.
        return (len(people),len(both),int(fresh),int(np.sum(cars['v100'][i]<10)),len(legs),round(float(down),4))
    values=[]
    for ss,nn in chains(g):
        points=np.array([[g.nodes[n].x,g.nodes[n].y,g.nodes[n].z] for n in nn])
        chord=np.linalg.norm(points[-1]-points[0])
        length=sum(g.segs[s].length for s in ss)
        slopes=np.diff(points,axis=0)
        # Segment travel lengths omit intersection areas. Compare node chords only.
        straight=round(float(chord/np.linalg.norm(slopes,axis=1).sum()),4)
        grade=round(float(np.max(np.abs(slopes[:,1])/np.linalg.norm(slopes,axis=1))),4)
        a,b=side(ss,nn),side(ss[::-1],nn[::-1])
        if (a[2],a[1],a[0]) < (b[2],b[1],b[0]):a,b=b,a;ss,nn=ss[::-1],nn[::-1]
        # Prefer arrivals with new routes, low opposing demand and unblocked receivers.
        score=round((a[2]-.8*b[2]+.15*(a[1]-b[1])+.01*(a[3]-b[3]))*(1-a[5]),3)
        reasons=[]
        if grade>.07 or straight<.985:reasons.append('geometry')
        if not a[4] or not b[4]:reasons.append('turns')
        if length<100:reasons.append('short')
        if a[2]<5:reasons.append('few_fresh')
        if a[1]<1.4*b[1]:reasons.append('weak_split')
        if a[5]>.35:reasons.append('spillback')
        if score<=0:reasons.append('no_priority')
        values.append((score,'+'.join(reasons) or 'test',' '.join(map(str,ss)),' '.join(map(str,nn)),
                       g.segs[ss[0]].road,round(length,1),straight,grade,*a,*b))
    return sorted(values,key=lambda r:(r[1]!='test',-r[0],r[2]))

def cameras():
    # Reuse pre-surveyed centre-line poses. The output includes installation parameters only.
    used=set()
    for r in rows(HERE.parent/'vision'/'sites'/'fix.csv'):
        k=int(r['segment'])
        if k in used:continue
        check(r['lanes']=='4' and float(r['extent'])>=46,'Camera geometry')
        used.add(k)
        yield (len(used)-1,k,*[float(r[q]) for q in 'x y z dx dy dz inner outer'.split()])

if __name__=='__main__':
    candidates=proposals()
    write_csv(HERE/'plan'/'streets.csv',
              'score screen segments nodes road length straight grade unique both_ends recent_both stopped next_legs slow_share reverse_unique reverse_both reverse_recent reverse_stopped reverse_next reverse_slow',
              candidates)
    cams=list(cameras())
    write_csv(HERE/'plan'/'poses.csv','index segment x y z dx dy dz inner outer',cams)
    print(len(candidates),'multi-segment streets,',sum(r[1]=='test' for r in candidates),'candidates,',len(cams),'camera poses')
    for v in candidates[:7]:print(v)
