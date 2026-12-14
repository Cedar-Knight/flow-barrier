"""Causal stock estimators. Inputs contain no vehicle identity, trajectory, label or seed."""
from dataclasses import dataclass
from math import floor


@dataclass(frozen=True)
class Readout:
    entries: float
    first_count: float
    mean_moving_speed: float
    exits: float | None = None
    last_count: float | None = None
    intermediate_in: float | None = None
    intermediate_out: float | None = None


class Pipe:
    def __init__(self, span, length, cap, first_space, last_space, correct, initial_inlet_count):
        self.cap=cap
        self.delay_scale=length/span
        self.first=first_space
        self.last=last_space
        self.correct=correct
        self.history=[]
        self.speed=None
        self.stock=min(float(cap),float(initial_inlet_count)*cap/first_space)

    def push(self, r):
        if r.mean_moving_speed>0:
            self.speed=r.mean_moving_speed if self.speed is None else .82*self.speed+.18*r.mean_moving_speed
        # A nominal prior before the first moving observation, in game units per frame.
        lag=self.delay_scale/max(.12,self.speed or .8)
        k=floor(lag)
        self.history.append(r.entries)
        p=len(self.history)-1-k
        estimate=(self.history[p]*(1-lag+k) if p>=0 else 0.)+(self.history[p-1]*(lag-k) if p>0 else 0.)
        out=estimate if r.exits is None else r.exits
        branch=(r.intermediate_in or 0)-(r.intermediate_out or 0)
        forecast=self.stock+r.entries+branch-out
        if self.correct:
            if r.last_count is None:raise ValueError("No downstream occupancy")
            # Low gain avoids treating a pile-up on a signal stop line as a uniform jam.
            anchor=self.cap*(r.first_count+r.last_count)/(self.first+self.last)
            forecast+=.13*(anchor-forecast)
        self.stock=max(0.,min(float(self.cap),forecast))
        return self.stock,estimate
