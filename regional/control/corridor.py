"""A topology-only choice. No car file, queue outcome or future scenario is read."""
from __future__ import annotations

import math
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE/'graph'))
from roadnet import Graph
from records import check, to_json


def angle(g,k,q):
    a,b=g.cells[k]
    b2,c=g.cells[q]
    check(b==b2,'Disconnected angle')
    x,y,z=(g.nodes[i] for i in (a,b,c))
    u,v=(y.x-x.x,y.z-x.z),(z.x-y.x,z.z-y.z)
    return (u[0]*v[0]+u[1]*v[1])/max(.001,math.hypot(*u)*math.hypot(*v))


def routing(g):
    through=defaultdict(set)
    for t in g.turns:
        i,j=g.by_id[t.source],g.by_id[t.target]
        if t.kind!='Relaxed' and g.lanes[t.source].passenger and g.lanes[t.target].passenger and i//2!=j//2:
            through[i].add(j)
    return through


def size(g,k):
    return sum(g.lanes[i].passenger for i in g.bucket[k])


def pick(g):
    turns=routing(g)
    candidates={k for k in g.cells if size(g,k)==size(g,k^1)==2 and
                not g.segs[k//2].restricted and g.segs[k//2].length>=22}
    incoming=defaultdict(set)
    for k,outs in turns.items():
        for q in outs:incoming[q].add(k)
    def walk(path,visited):
        k=path[-1]
        if len(path)>=2:
            yield path
        if len(path)>=6:return
        for j in sorted(turns[k]&candidates):
            if k^1 in turns[j^1] and g.cells[j][1] not in visited and angle(g,k,j)>=.20:
                yield from walk(path+(j,),visited|{g.cells[j][1]})
    options=[]
    for k in sorted(candidates):
        for path in walk((k,),set(g.cells[k])):
            length=sum(g.segs[q//2].length for q in path)
            ids={q//2 for q in path}
            if length<90:continue
            straight=sum(angle(g,a,b) for a,b in zip(path,path[1:]))/(len(path)-1)
            # Require a legal competing approach to B, away from the final endpoint.
            for j,b in enumerate(path):
                for c in sorted(incoming[b]):
                    if c//2 in ids or not size(g,c) or g.segs[c//2].length<22:continue
                    if g.cells[c][0] in {n for a in path for n in g.cells[a]}:continue
                    mid=abs(j/len(path)-.5)
                    # Prefer an interior junction, a continuous street and a distinct side arm.
                    priority=(int(j>0),int(len(path)>=3),len(path),int(g.nodes[g.cells[b][0]].lights),
                              -round(mid,4),round(straight,4),-round(abs(angle(g,c,b)),4),round(length,2))
                    options.append((priority,path,j,c))
    check(options,'No admissible arterial and approach')
    score,path,j,c=max(options,key=lambda r:(r[0],tuple(-x for x in r[1]),-r[3]))
    return {'path':list(path),'reverse':[k^1 for k in reversed(path)],
            'join':j,'junction':g.cells[path[j]][0],'side':c,
            'physical_segments':[k//2 for k in path],'length':round(sum(g.segs[q//2].length for q in path),3),
            'options':len(options),'eligible_segments':len(candidates)//2,
            'signals':[g.nodes[g.cells[q][1]].lights for q in path],
            'sources':'Topology, turn permissions and geometry only'}


if __name__=='__main__':
    for p in sys.argv[1:] or sorted((HERE/'data').iterdir()):
        graph=Graph(p)
        try:print(p,pick(graph))
        except ValueError as ex:print(p,ex)
