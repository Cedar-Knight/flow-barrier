"""Directed road segmentation with lossless lane ports on uncomplicated chains."""
from __future__ import annotations

import collections
from collections import Counter, defaultdict
import heapq
import math
from pathlib import Path

from records import check, rows, write_csv

# Geometry follows segment orientation. Lane curves in the input follow actual travel direction.
Node=collections.namedtuple("Node", "id x y z lights junction special flags")
Segment=collections.namedtuple("Segment","id a b length road invert restricted flags")
Lane=collections.namedtuple("Lane","id segment slot a b length speed width lateral passenger kind category arrows cost space")
Turn=collections.namedtuple("Turn","source node target kind distance group")
GAP=7.5   # standstill storage proxy in game units per car, not an observed jam density
KPH=50.0  # TMPE.API.Traffic.ApiConstants.SPEED_TO_KMPH


def graph_id(seg,a):
    check(a in (seg.a,seg.b) and seg.a!=seg.b,"Invalid segment endpoints")
    return 2*seg.id+int(a==seg.b)


def read_network(folder):
    nodes={}
    segments={}
    lanes={}
    turns=[]
    for r in rows(folder/'nodes.csv'):
        n=Node(int(r['node']),*(float(r[k]) for k in 'xyz'),*(int(r[k]) for k in ('lights','junction','limit','flags')))
        check(n.id not in nodes,'Duplicate node')
        nodes[n.id]=n
    for r in rows(folder/'segments.csv'):
        s=Segment(int(r['segment']),int(r['a']),int(r['b']),float(r['length']),r['road'],
                  int(r['invert']),int(r['restricted']),int(r['flags']))
        check(s.id not in segments and s.a in nodes and s.b in nodes and s.length>0,'Invalid road')
        segments[s.id]=s
    for r in rows(folder/'lanes.csv'):
        l,speed=float(r['length']),float(r['speed'])
        check(l>0 and speed>0,'Unusable lane length or speed')
        cost=round(l*3.6/(speed*KPH)*1_000_000)
        lane=Lane(*(int(r[k]) for k in ('id','segment','slot','a','b')),l,speed,float(r['width']),float(r['lateral']),
                  *(int(r[k]) for k in ('passenger','kind','category','arrows')),cost,max(1,int(l//GAP)))
        s=segments[lane.segment]
        backward=bool(int(r['direction'])&2)!=bool(s.invert)
        check((lane.a,lane.b)==((s.b,s.a) if backward else (s.a,s.b)),'Direction / invert mismatch')
        check(lane.id not in lanes,'Duplicate lane')
        lanes[lane.id]=lane
    external=[]
    for r in rows(folder/'turns.csv'):
        t=Turn(int(r['lane']),int(r['node']),int(r['target']),r['type'],int(r['distance']),int(r['group']))
        check(t.source in lanes and lanes[t.source].b==t.node,'Turn start')
        if t.target not in lanes:
            external.append(t)
            continue
        check(lanes[t.target].a==t.node and lanes[t.target].segment==int(r['to_segment']),'Turn direction')
        check(t.kind in ('Default','LaneConnection','Relaxed'),'Unknown turn')
        turns.append(t)
    return nodes,segments,lanes,turns,external


class Graph:
    def __init__(self, folder, pins=()):
        self.folder=Path(folder)
        self.nodes,self.segs,self.lanes,self.turns,self.external=read_network(self.folder)
        self.ends=defaultdict(set)
        self.by_id={}
        self.bucket=defaultdict(list)
        self.cells={}
        self.by_slot={}
        self.via=defaultdict(list)
        for l in self.lanes.values():
            key=(l.segment,l.slot)
            check(key not in self.by_slot,'Nonunique segment + lane slot')
            self.by_slot[key]=l.id
            k=graph_id(self.segs[l.segment],l.a)
            self.bucket[k].append(l.id)
            self.cells[k]=(l.a,l.b)
            self.by_id[l.id]=k
            self.ends[l.a].add(l.segment)
            self.ends[l.b].add(l.segment)
        for t in self.turns:self.via[t.node].append(t)
        self.locked=set(pins)|{t.node for t in self.external}
        self._contract()

    def signature(self,k):
        s=self.segs[k//2]
        return s.road, s.restricted, tuple(sorted(
            (l.speed,l.width,l.kind,l.category,l.passenger) for l in (self.lanes[i] for i in self.bucket[k])))

    def _candidate(self,n):
        v=self.nodes[n]
        if n in self.locked:return 'pinned',[]
        if v.lights:return 'signal',[]
        if len(self.ends[n])!=2 or v.junction:return 'junction_or_end',[]
        if v.special:return 'protected',[]
        left,right=sorted(self.ends[n])
        joins=[]
        for p,q in [(left,right),(right,left)]:
            src=graph_id(self.segs[p],n)^1
            dst=graph_id(self.segs[q],n)
            if (src in self.cells)!=(dst in self.cells):return 'direction',[]
            if src not in self.cells:continue
            if self.signature(src)!=self.signature(dst):return 'capacity_or_rule',[]
            if self.segs[p].restricted:return 'restriction',[]
            joins.append((src,dst))
        if not joins:return 'empty',[]
        ins,outs=set(),set()
        for t in self.via[n]:
            if (self.by_id[t.source],self.by_id[t.target]) not in joins or t.kind!='Default':
                return 'turn_or_exception',[]
            ins.add(t.source);outs.add(t.target)
        if ins!={i for src,_ in joins for i in self.bucket[src]} or outs!={i for _,dst in joins for i in self.bucket[dst]}:
            return 'incomplete_route',[]
        return 'merged',joins

    def _contract(self):
        self.node_rule={}
        successor,predecessor={},{}
        for n in sorted(self.nodes):
            reason,joins=self._candidate(n)
            self.node_rule[n]=reason
            for a,b in joins:
                check(a not in successor and b not in predecessor,'Branch inside chain')
                successor[a]=b
                predecessor[b]=a
        # Pin all unanchored ring nodes rather than eliminate a whole cycle.
        reached=set()
        for k in self.cells:
            if k in predecessor:continue
            while k is not None:
                check(k not in reached,'Overlapping chains')
                reached.add(k)
                k=successor.get(k)
        if len(reached)<len(self.cells):
            self.locked.update(self.cells[k][0] for k in self.cells if k not in reached)
            return self._contract()
        self.edges={}
        self.placement={}
        for start in sorted(set(self.cells)-set(predecessor)):
            k=start
            chain=[]
            while k is not None:
                self.placement[k]=(start,len(chain))
                chain.append(k)
                k=successor.get(k)
            self.edges[start]=tuple(chain)
        self.pin={n for n,key in self.node_rule.items() if key!='merged'}
        self.boundary={i for i,lane in self.lanes.items() if lane.a in self.pin}
        check(self.boundary=={i for start in self.edges for i in self.bucket[start]},'Missing entrance')
        check(len(self.placement)==len(self.cells),'Lost cell')
        self.project={i:self.placement[k][0] for i,k in self.by_id.items()}
        self.links=defaultdict(list)
        for t in self.turns:self.links[t.source].append(t)
        for v in self.links.values():v.sort(key=lambda t:(t.target,t.kind,t.distance))

    def endpoint(self,e):
        chain=self.edges[e]
        return self.cells[chain[0]][0],self.cells[chain[-1]][1]

    def cost_graph(self,relaxed):
        # Each lane is a vertex at its own entrance. A transition pays the cost of the lane just traversed.
        full={i:[(t.target,self.lanes[i].cost) for t in self.links[i] if relaxed or t.kind!='Relaxed']
              for i in self.lanes}
        reduced={}
        for port in sorted(self.boundary):
            frontier={port:0}
            for k in self.edges[self.project[port]]:
                check(frontier and set(frontier)<=set(self.bucket[k]),'Unreachable cell inside macro edge')
                out={}
                for i,w in frontier.items():
                    for j,c in full[i]:
                        out[j]=min(w+c,out.get(j,10**18))
                frontier=out
            check(set(frontier)<=self.boundary,'Dangling compressed lane')
            reduced[port]=sorted(frontier.items())
        return full,reduced

    def dump(self,out):
        write_csv(out/'nodes.csv','node x z signal reason',
                  ((n,self.nodes[n].x,self.nodes[n].z,self.nodes[n].lights,self.node_rule[n]) for n in sorted(self.pin)))
        write_csv(out/'edges.csv','edge a b road lanes passenger_count length storage cells',
                  ((e,*self.endpoint(e),self.segs[e//2].road,len(self.bucket[e]),
                    sum(self.lanes[i].passenger for i in self.bucket[e]),
                    round(sum(self.segs[k//2].length for k in chain),4),
                    sum(self.lanes[i].space for k in chain for i in self.bucket[k]),len(chain))
                    for e,chain in self.edges.items()))
        def expanded():
            for e,chain in self.edges.items():
                length=0
                for pos,k in enumerate(chain):
                    end=length+self.segs[k//2].length
                    for i in sorted(self.bucket[k]):
                        lane=self.lanes[i]
                        yield (e,pos,k,lane.segment,lane.slot,i,lane.a,lane.b,round(length,4),round(end,4),
                               lane.length,lane.cost,lane.space)
                    length=end
        write_csv(out/'lane-map.csv','edge order cell segment slot lane a b begin end lane_length free_us storage',expanded())
        write_csv(out/'turns.csv','edge via next_edge source target type distance group',
                  ((self.project[t.source],t.node,self.project[t.target],t.source,t.target,t.kind,t.distance,t.group)
                   for t in self.turns if t.node in self.pin))
        write_csv(out/'internal.csv','edge via source target type distance group',
                  ((self.project[t.source],t.node,t.source,t.target,t.kind,t.distance,t.group)
                   for t in self.turns if t.node not in self.pin))
        write_csv(out/'ports.csv','relaxed source target free_us',
                  ((int(soft),s,d,c) for soft in (False,True) for s,targets in self.cost_graph(soft)[1].items() for d,c in targets))


def shortest(graph,start):
    costs={start:0}
    q=[(0,start)]
    while q:
        c,i=heapq.heappop(q)
        if c!=costs[i]:continue
        for j,k in graph[i]:
            nxt=c+k
            if nxt<costs.get(j,10**18):
                costs[j]=nxt
                heapq.heappush(q,(nxt,j))
    return costs


def audit_static(g):
    result=dict(nodes=len(g.nodes),retained=len(g.pin),segments=len(g.segs),directed=len(g.cells),
                edges=len(g.edges),lanes=len(g.lanes),turns=len(g.turns),outside=len(g.external),
                signals=sum(v.lights for v in g.nodes.values()),reasons=dict(Counter(g.node_rule.values())),
                lanes_kept=len(g.project),max_chain=max(map(len,g.edges.values())),ports=len(g.boundary),
                storage=sum(l.space for l in g.lanes.values()))
    check(not g.external,'Transition to a lane outside car network')
    for relaxed,name in [(False,'ordinary'),(True,'including_relaxed')]:
        full,short=g.cost_graph(relaxed)
        hits=diff=maxcost=0
        for i in sorted(short):
            original=shortest(full,i)
            truth={k:v for k,v in original.items() if k in short}
            candidate=shortest(short,i)
            diff+=len(truth.keys()^candidate.keys())
            hits+=len(truth)
            if truth!=candidate:
                maxcost=max(maxcost,max(abs(v-candidate[k]) for k,v in truth.items() if k in candidate))
        result[name]=dict(pairs=len(short)**2,reachable=hits,reachability_errors=diff,max_cost_error_us=maxcost)
        check(not diff and not maxcost,'Network contraction failed, retry with pinned segments')
    return result
