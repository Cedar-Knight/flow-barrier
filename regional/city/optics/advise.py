"""Single-clock, image-only replay of a local advisory. Never controls a lane.

Inputs are optical counts for co-oriented sites. Traffic labels,
segment metadata and the scoring process are not dependencies of this module.
"""
from dataclasses import dataclass
import math
from pathlib import Path
import sys
sys.path.append(str(Path(__file__).resolve().parents[2]/'vision'))
from window import pressure,vote


@dataclass(frozen=True)
class Reading:
    site:int
    frame:int
    time:float
    arrival:int
    pair:tuple | None

    @staticmethod
    def parse(row):
        site=int(row['site'])
        t=float(row['t'])
        frame=int(row['frame'])
        done=int(row['complete_tick'])
        valid,gap,model=(float(row[k]) for k in ('valid','gap','model_ms'))
        if not all(math.isfinite(x) for x in (t,valid,gap,model)) or min(t,gap,frame,done,site)<0:
            raise ValueError('Invalid camera clock')
        pair=[]
        if valid>=104 and gap<=21 and model>=0:
            for side in ('f','b'):
                n=int(row['pairs_'+side])
                stock=float(row['stock_'+side])
                fraction=float(row['stopped_'+side])
                if not (math.isfinite(stock) and stock>=0 and n>=0 and 0<=fraction<=1):
                    raise ValueError('Invalid camera count')
                pair.append(pressure(2*n,stock,stock*fraction))
        return Reading(site,frame,t,done,tuple(pair) if pair else None)


def decisions(rows,sites,opportunities):
    """Only observations available by each tick. A fresh failure vetoes fallback."""
    slots={i:[] for i in sites}
    for row in rows:
        i=int(row['site'])
        if i not in slots:continue
        current=Reading.parse(row)
        series=slots[i]
        if current.frame!=len(series) or (series and (current.time<=series[-1].time or current.arrival<series[-1].arrival)):
            raise ValueError('Broken site sequence')
        series.append(current)
    consumed={k:0 for k in slots}
    previous=-1
    for t in opportunities:
        if t<=previous:raise ValueError('Noncausal poll sequence')
        previous=t
        readings={}
        for k,series in slots.items():
            at=consumed[k]
            while at<len(series) and series[at].time<=t and series[at].arrival<=t:
                at+=1
            consumed[k]=at
            found=series[at-1] if at else None
            readings[k]=found.pair if found and t-found.time<=28 else None
        yield t,readings


def mean_vote(pairs):
    if not pairs:raise ValueError('Empty advisory')
    if any(pair is None for pair in pairs):return None
    return vote(*(math.fsum(side)/len(pairs) for side in zip(*pairs,strict=True)))
