"""Uncontrolled A/A repeats. Measure the duration of directional waiting excess."""
from pathlib import Path
import json
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from audit import RUNS,EVID,check,rows,digest,write_csv

WIDTH=256
BINS=32
EPOCHS=WIDTH//8

def longest(values):
    length=best=0
    for good in values:
        length=length+1 if good else 0
        best=max(best,length)
    return best*WIDTH

def tally(road,reverse,neighbours):
    total,stand=road
    back,waiting=reverse
    count,slow=neighbours
    observed=count>=8
    spare=observed&(slow*100<=count*35)
    margin=stand-waiting
    stats=dict(positive=longest(margin>0),one=longest(margin>=EPOCHS),two=longest(margin>=2*EPOCHS),
               one_with_receiver=longest((margin>=EPOCHS)&spare),unknown_downstream=int((~observed).sum()),
               peak_difference=float(margin.max())/EPOCHS,
               mean_difference=round(float(margin.mean())/EPOCHS,5))
    data=[dict(end=WIDTH*(j+1),cars=int(total[j]),near=int(stand[j]),opposed=int(back[j]),opposed_near=int(waiting[j]),
             onward=int(count[j]),onward_near=int(slow[j]),margin=int(margin[j])/EPOCHS,
             receiver=int(spare[j]) if observed[j] else None) for j in range(len(margin))]
    return stats,data

def survey(folder,context,meta,chains,bins=BINS,coverage=None):
    from sites import Graph,graph_id,city_index
    from view.pair import projection
    graph=Graph(folder)
    for key in ('cars.bin','lanes.csv','nodes.csv','segments.csv','turns.csv'):
        check(digest(folder/key)==context['files'][key],'Unmatched raw file '+key)
    cars,index=city_index(graph,folder)
    ok,proof=projection(folder,cars)
    check(int(cars['t'].max())==WIDTH*bins,'Survey horizon')
    if meta is not None:check(proof==meta,'A/A projection')
    else:check(coverage is not None,'Missing projection record')
    if coverage is not None:coverage[folder.name]=proof
    links={}
    for leg,raw in index.items():
        if leg<0:continue
        ids=raw[ok[raw]&(cars['t'][raw]>0)]
        times=(cars['t'][ids].astype(int)-1)//WIDTH
        links[leg]=np.array([np.bincount(times,minlength=bins),np.bincount(times[cars['v100'][ids]<10],minlength=bins)])
    def gather(codes):
        return sum((links[k] for k in set(codes) if k in links),np.zeros((2,bins),int))
    results=[];series=[]
    for i,chain in enumerate(chains):
        for step in (1,-1):
            ss=[int(x) for x in chain['segments'].split()][::step]
            nodes=[int(x) for x in chain['nodes'].split()][::step]
            arcs=[graph_id(graph.segs[s],node) for s,node in zip(ss,nodes)]
            opposite=[graph_id(graph.segs[s],node) for s,node in zip(ss,nodes[1:])]
            downstream={graph.by_id[t.target] for t in graph.via[nodes[-1]] if t.source in graph.by_id and
                        graph.by_id[t.source]==arcs[-1] and t.kind=='Default' and t.target in graph.by_id and
                        graph.by_id[t.target]//2!=ss[-1]}
            check(set(arcs).isdisjoint(opposite),'Chain direction')
            summary,records=tally(gather(arcs),gather(opposite),gather(downstream))
            key=dict(run=folder.name,site=i,direction=step)
            results.append(dict(**key,origin=nodes[0],destination=nodes[-1],screen=chain['screen'],legs=len(downstream),**summary))
            series.extend(dict(**key,**r) for r in records)
    return results,series

def main():
    context=json.loads((EVID/'aa/summary.json').read_text())
    spec=json.loads((EVID/'view/maps.json').read_text())
    chains=list(rows(HERE/'streets.csv'))
    check(len(chains)==35 and spec['names']==['quietB','quietC'],'Original A/A setup')
    summary=[];data=[]
    for name in spec['names']:
        a,b=survey(RUNS/name,context[name],spec[name],chains)
        summary+=a;data+=b
    paired=[]
    for a,b in zip(summary[:70],summary[70:],strict=True):
        keys=('site','direction','origin','destination','screen','legs')
        check(all(a[k]==b[k] for k in keys),'Inconsistent road geometry')
        paired.append(dict(**{k:a[k] for k in keys},
            **{k+'_both':min(a[k],b[k]) for k in ('positive','one','two','one_with_receiver')}))
    target=EVID/'siting'
    target.mkdir(exist_ok=True,parents=True)
    for name,records in [('persistence',paired),('spells',summary),('wait_bins',data)]:
        write_csv(target/(name+'.csv'),list(records[0]),(list(x.values()) for x in records))
    for group in (paired,[r for r in paired if r['screen']=='test']):
        print('directions',len(group))
        for k in ('positive_both','one_both','two_both','one_with_receiver_both'):
            r=max(group,key=lambda a:a[k])
            print(k,r[k],r['site'],r['direction'],r['screen'],'>=4864',sum(x[k]>=4864 for x in group))

if __name__=='__main__':main()
