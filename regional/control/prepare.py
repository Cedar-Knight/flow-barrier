"""Build physical service cells and empirical route fragments for the mesoscopic replay.

Only this offline preparer and the simulator's truth evaluator see the complete car file.
Controllers receive a field of local moments. They cannot read schedules or path labels.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import math
from pathlib import Path
import numpy as np

from corridor import Graph,HERE,pick,routing,size
from records import read_vehicles,write_csv,check,to_json,digest
from flows import decode,sort_cars,runs
from roadnet import KPH


def background(g,folder,links):
    cars=sort_cars(read_vehicles(folder))
    _,cell=decode(g,cars)
    first,_=runs(cars,cell)
    sequences=defaultdict(list)
    for i in first:sequences[int(cars['identity'][i])].append(int(cell[i]))
    dropped=0
    result=[]
    for person,path in sequences.items():
        options=[]
        cur=[]
        visited=set()
        for k in path:
            if not k or not size(g,k) or k in visited or len(cur)>=36 or (cur and k not in links[cur[-1]]):
                if cur:options.append(cur)
                cur=[]
                visited=set()
            if k and size(g,k):
                cur.append(k)
                visited.add(k)
        if cur:options.append(cur)
        if not options or max(map(len,options))<2:
            dropped+=1
            continue
        # One unit of background demand per retained identity. Origins and destinations are
        # limited to what was actually seen. No prediction or extrapolation of missing paths.
        selected=max(options,key=len)
        result.append(selected)
    return result,dropped


def stations(g,c):
    path=c['path'];j=c['join'];n=len(path)
    # Two finite upstream approach pads, a competing side road and one site per physical strip.
    # The admission pads are part of the experiment. They do not imply installed equipment.
    slots=[('west_entry',-1,0,0),('east_entry',n,1,0),('branch',j-.5,2,c['side'])]
    slots.extend(('road',i,0 if i<j else 1,k) for i,k in enumerate(path))
    # Diminishing marginal coverage of two end demands, two junction approaches, two outlets,
    # propagation through each zone and side demand. Only geometry and topology enter the prior.
    risks=[(-1,0,2.7),(n,1,2.7),(j-1,0,2.1),(j,1,2.1),(0,0,1.7),(n-1,1,1.7),(j-.5,2,1.55)]
    for i,k in enumerate(path):
        tip=g.nodes[g.cells[k][1]]
        weight=.25+.24*tip.lights+.13*max(0,len(g.ends[tip.id])-2)
        risks.append((i,0 if i<j else 1,weight))
    # Coverage measures the information supplied about a pressure term. Closely spaced stations
    # on the same side of an unsignalized stretch overlap more than stations across a junction.
    def value(st,location,owner):
        name,loc,zone,k=st
        if name=='branch' or owner==2:return float(name=='branch' and owner==2)
        transmission=1. if zone==owner else .24
        if name.endswith('_entry') and location not in (-1,n):transmission*=.47
        if name=='road' and location in (-1,n):transmission*=.65
        return transmission*math.exp(-.62*abs(loc-location))
    prior=np.array([[value(s,p,o) for p,o,w in risks] for s in slots])
    weights=np.array([w for p,o,w in risks])
    rank=[];marginal=[];residual=np.ones(len(weights))
    while len(rank)<len(slots):
        gain=prior@(residual*weights)
        k=max((i for i in range(len(slots)) if i not in rank),key=lambda i:(gain[i],-i))
        rank.append(k);marginal.append(round(float(gain[k]),6))
        residual*=1-prior[k]
    return [dict(id=i,kind=s[0],position=s[1],zone=s[2],cell=s[3],rank=rank.index(i)+1,
                 marginal=marginal[rank.index(i)]) for i,s in enumerate(slots)]


def prepare(folder,out):
    g=Graph(folder)
    c=pick(g)
    links=routing(g)
    paths,omitted=background(g,folder,links)
    geometry=c['path']
    east=c['join']
    source_routes=[geometry,c['reverse'],[c['side']]+geometry[east:]]
    for r in paths+source_routes:
        check(all(b in links[a] for a,b in zip(r,r[1:])),'Unpermitted turn')
    sites=stations(g,c)
    # Major street grouping follows connected geometry. Opposing movements at J share a phase.
    major={}
    entering=defaultdict(list)
    for k,(a,b) in g.cells.items():
        if size(g,k)>0:entering[b].append(k)
    for n,ins in entering.items():
        trunk=sorted(ins,key=lambda k:(-int(k in geometry or k in c['reverse']),-size(g,k),k))[0]
        axis=trunk
        s=g.nodes[n]
        for k in ins:
            a=g.nodes[g.cells[k][0]];b=g.nodes[g.cells[axis][0]]
            v,w=(s.x-a.x,s.z-a.z),(s.x-b.x,s.z-b.z)
            cos=abs(v[0]*w[0]+v[1]*w[1])/max(.001,math.hypot(*v)*math.hypot(*w))
            major[k]=k==axis or cos>.68
    for k in geometry+c['reverse']:major[k]=True
    major[c['side']]=False
    panel=out/folder.name
    panel.mkdir(parents=True,exist_ok=True)
    write_csv(panel/'sites.csv','id kind position zone cell rank marginal',
              ([r[k] for k in 'id kind position zone cell rank marginal'.split()] for r in sites))
    def spec():
        for k in sorted(g.cells):
            lanes=[g.lanes[i] for i in g.bucket[k] if g.lanes[i].passenger]
            if not lanes:continue
            a,b=g.cells[k]
            length=g.segs[k//2].length
            speed=min(i.speed for i in lanes)*KPH/3.6
            yield k,a,b,round(length,4),len(lanes),max(1,math.ceil(length/speed)),max(1,int(length//7.5)),g.nodes[b].lights,int(major[k])
    write_csv(panel/'cells.csv','id a b length lanes travel_s storage_each signal priority',spec())
    write_csv(panel/'movements.csv','source target',((k,b) for k in sorted(links) for b in sorted(links[k])))
    write_csv(panel/'routes.csv','stream cells',((k,' '.join(map(str,p))) for k,p in zip(['A','R','C']+['H']*len(paths),source_routes+paths)))
    c.update(ambient=len(paths),omitted=omitted,background_cells=len(set(i for p in paths for i in p)),
             short_join=geometry[:east],receiving=geometry[east:],
             order=sorted(range(len(sites)),key=lambda x:sites[x]['rank']),
             map_sha256=digest(folder/'segments.csv'),files={n:digest(panel/n) for n in ('cells.csv','movements.csv','sites.csv','routes.csv')})
    to_json(panel/'layout.json',c)
    print(folder.name,c['physical_segments'],'sites',c['order'],'H',len(paths),'J',c['junction'],flush=True)
    return c


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--source',type=Path,default=HERE/'data')
    ap.add_argument('--out',type=Path,default=HERE/'inputs')
    ap.add_argument('--maps',nargs='*')
    a=ap.parse_args()
    for city in a.maps or sorted(d.name for d in a.source.iterdir() if d.is_dir()):
        prepare(a.source/city,a.out)
