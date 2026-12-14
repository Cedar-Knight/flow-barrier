"""Causal road-stock estimators for anonymous records on a closed strip.

An instrument owns its local rolling counts. The coordinator never receives a
car ID, trajectory or reference label. See stock_plan.md for the protocol.
"""
from bisect import bisect_right
from dataclasses import dataclass
from math import isfinite

WINDOW=128
SPAN=72
LAG=90
CORRECTION=.13
FIELDS=('inlet','balance','ends','correct_ends','centre','three','correct_three','five','correct_five')


@dataclass(frozen=True)
class Sample:
    time: float
    pairs: tuple[int,int]
    stock: tuple[float,float]
    quality: bool


class Local:
    def __init__(self):
        self.times=[]
        self.readings={}
        self.total=[]

    def push(self,frame):
        t=frame.time
        if not (isfinite(t) and t>=0 and (not self.times or t>self.times[-1]) and
                len(frame.pairs)==len(frame.stock)==2 and all(isinstance(n,int) and 0<=n<=128
                for n in frame.pairs) and all(isfinite(n) and n>=0 for n in frame.stock)):
            raise ValueError('Local observation')
        before=self.count(t-WINDOW)
        totals=tuple(n+m for n,m in zip(frame.pairs,before))
        if self.total and any(a<b for a,b in zip(totals,self.total[-1])):
            raise ValueError('Rolling counts missing a frame')
        self.times.append(t)
        self.readings[t]=frame
        self.total.append(totals)

    def count(self,t):
        k=bisect_right(self.times,t)-1
        return self.total[k] if k>=0 else (0,0)


class Correction:
    """Update once per accepted poll using the earlier 0.13 anchor gain."""
    def __init__(self):
        self.previous=0
        self.prior={}

    def apply(self,difference,anchors):
        change=difference-self.previous
        self.previous=difference
        for label,value in anchors.items():
            predicted=self.prior.get(label,0.)+change
            self.prior[label]=max(0.,predicted+CORRECTION*(value-predicted))
        return {'correct_'+k:v for k,v in self.prior.items()}


class Segment:
    """Inputs in instrument order. Endpoints come first, then the interior."""
    def __init__(self,n):
        if n not in (2,5):raise ValueError('Two or five stations')
        self.sites=[Local() for _ in range(n)]
        self.filters=[Correction(),Correction()]
        self.last=0

    def forecast(self,at,side):
        sensors=self.sites
        incoming=sensors[side]
        a=incoming.count(at)[side]
        b=sensors[1-side].count(at)[side]
        raw=a-b
        delayed=a-incoming.count(at-LAG)[side]
        def scaled(group):
            return SPAN*sum(sensors[j].readings[at].stock[side] for j in group)/(26*len(group))
        anchors={'ends':scaled([0,1])}
        result=dict(incoming=a,outgoing=b,signed=raw,inlet=delayed,balance=max(0,raw))
        if len(sensors)==5:
            result['centre']=scaled([3])
            anchors['three']=scaled([0,1,3])
            anchors['five']=scaled(range(5))
        result.update(anchors)
        result.update(self.filters[side].apply(raw,anchors))
        return result

    def poll(self,t,received):
        if t<=self.last or len(received)!=len(self.sites):raise ValueError('Poll order or dimensions')
        self.last=t
        if any(r is None for r in received):return None,'missing',None
        shared=None
        for site,history in zip(self.sites,received):
            for pkt in history:
                if pkt.time>t:raise ValueError('Lookahead')
                site.push(pkt)
            here={pkt.time for pkt in history}
            shared=here if shared is None else shared&here
        if not shared:return None,'unaligned',None
        at=max(shared)
        if t-at>28:return None,'stale',None
        grade='good' if all(s.readings[at].quality for s in self.sites) else 'partial'
        return at,grade,[self.forecast(at,d) for d in range(2)]
