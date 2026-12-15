"""Separate-axis screen of game body envelopes. Descriptive proxy, not a crash detector."""
from collections import defaultdict
import csv
from itertools import groupby
import math
from pathlib import Path
from typing import NamedTuple

class Body(NamedTuple):
    vehicle:int
    root:int
    affected:bool
    target:bool
    x:float
    y:float
    z:float
    fx:float
    fz:float
    width:float
    height:float
    length:float

    @classmethod
    def read(cls,r):
        v=cls(int(r['vehicle']),int(r['root']),r['affected']=='1',r['target']=='1',
              *(float(r[k]) for k in 'x y z fx fz width height length'.split()))
        if not (all(math.isfinite(x) for x in v[4:]) and abs(math.hypot(v.fx,v.fz)-1)<.001 and
                v.width>0 and v.length>0 and v.height>0 and v.vehicle>0 and v.root>0):
            raise ValueError('Invalid body envelope')
        return v

def axis(projector,neighbour,fx,fz):
    # Projection onto the first body's longitudinal or lateral axis.
    dx=projector.x-neighbour.x;dz=projector.z-neighbour.z
    def reach(body):
        return .5*(body.length*abs(body.fx*fx+body.fz*fz)+body.width*abs(body.fx*fz-body.fz*fx))
    return abs(dx*fx+dz*fz)-reach(projector)-reach(neighbour)

def gap(a,b):
    return max(axis(a,b,a.fx,a.fz),axis(a,b,a.fz,-a.fx),
               axis(b,a,b.fx,b.fz),axis(b,a,b.fz,-b.fx))

def analyse(rows):
    byphase=defaultdict(lambda:dict(occupied_ticks=0,proximate_pairs=0,opposing_pairs=0,
                overlap_pairs=0,opposing_overlap_pairs=0,near_20cm_pairs=0,min_axis_m=None,min_opposing_axis_m=None))
    worst={};last=0
    spans=defaultdict(lambda:[0,None,None])
    for (t,state),items in groupby(rows,key=lambda r:(int(r['tick']),int(r['state']))):
        if t<=last or not 0<=state<=3:raise ValueError('Unordered or duplicate body group')
        last=t
        stats=byphase[state]
        stats['occupied_ticks']+=1
        objects=[Body.read(r) for r in items]
        if len({a.vehicle for a in objects})!=len(objects) or not any(a.target for a in objects):
            raise ValueError('Missing actor or duplicate body')
        active={a.root for a in objects if a.target}
        if any(a.affected!=(a.root in active) for a in objects):raise ValueError('Inconsistent articulated group')
        for a in objects:
            if not a.affected:continue
            for b in objects:
                if b.root==a.root or (b.affected and b.vehicle<=a.vehicle):continue
                if abs(a.y-b.y)>max(a.height,b.height)+.5:continue
                if math.hypot(a.x-b.x,a.z-b.z)>10+.5*(math.hypot(a.width,a.length)+math.hypot(b.width,b.length)):continue
                opposing=a.fx*b.fx+a.fz*b.fz<-.5
                d=round(gap(a,b),4)
                stats['proximate_pairs']+=1
                stats['opposing_pairs']+=int(opposing)
                stats['overlap_pairs']+=int(d<0)
                stats['opposing_overlap_pairs']+=int(d<0 and opposing)
                stats['near_20cm_pairs']+=int(0<=d<.2)
                for name in ('min_axis_m','min_opposing_axis_m') if opposing else ('min_axis_m',):
                    if stats[name] is None or d<stats[name]:stats[name]=d
                key=state,min(a.root,b.root),max(a.root,b.root),opposing
                if d<0:
                    series=spans[key]
                    series[0]+=1
                    if series[1] is None:series[1]=t
                    series[2]=t
                if key not in worst or d<worst[key]['gap_m']:
                    worst[key]=dict(tick=t,state=state,ego=a.vehicle,ego_root=a.root,other=b.vehicle,other_root=b.root,
                       opposing=int(opposing),gap_m=d,center_m=round(math.hypot(a.x-b.x,a.z-b.z),4),
                       x=a.x,z=a.z,other_x=b.x,other_z=b.z,dot=round(a.fx*b.fx+a.fz*b.fz,4))
    for key,r in worst.items():
        count,start,end=spans.get(key,(0,None,None))
        r.update(overlap_pair_samples=count,first_overlap=start,last_overlap=end)
    return dict(byphase),sorted(worst.values(),key=lambda x:x['gap_m'])

def locate(items,strip):
    """Position the midpoint of the worst envelope approach on the chain chord.

    Negative or >100% stations are outside the two surveyed endpoints. Both
    extremes are deliberately kept in the evidence, including the junctions.
    """
    def point(r,p):
        return (float(r[p+'x']),float(r[p+'z']))
    a=point(strip[0],'a' if int(strip[0]['positive']) else 'b')
    b=point(strip[-1],'b' if int(strip[-1]['positive']) else 'a')
    dx=b[0]-a[0];dz=b[1]-a[1];length=math.hypot(dx,dz)
    if not length>1:raise ValueError('Insufficient chord')
    for v in items:
        x=(v['x']+v['other_x'])*.5-a[0]
        z=(v['z']+v['other_z'])*.5-a[1]
        m=(x*dx+z*dz)/length
        zone='before' if m<0 else 'after' if m>length else 'on'
        v.update(at_chord_m=round(m,3),lateral_m=round((x*dz-z*dx)/length,3),
                 chain_chord_m=round(length,3),zone_at_min=zone)

def screen(folder):
    expanded=(folder/'proximity.txt').exists()
    def records(name):
        with (folder/name).open(encoding='utf-8-sig',newline='') as f:
            yield from csv.DictReader(f)
    if expanded and (folder/'proximity.txt').read_text().strip()!='all-assigned-every-tick':
        raise ValueError('Unknown body sampling policy')
    # Join the independent 4-tick lane ledger to the high-frequency
    # rectangle records. A missing file cannot pass as zero overlaps.
    expected={(int(q['tick']),int(q['state']),int(q['vehicle'])) for q in records('witness.csv')
        if q['assigned']=='1' and (expanded or q['intersect']=='1' and q['state'] in ('0','3'))}
    found=set()
    def read():
        for r in records('footprints.csv'):
            if r['target']=='1' and int(r['tick'])%4==0:
                found.add((int(r['tick']),int(r['state']),int(r['vehicle'])))
            yield r
    byphase,items=analyse(read())
    locate(items,list(records('strip.csv')))
    if expected!=found:raise ValueError('Incomplete independent occupancy join '+str((len(expected-found),len(found-expected))))
    for state,value in byphase.items():
        selected=[r for r in items if r['state']==state]
        if sum(r['overlap_pair_samples'] for r in selected)!=value['overlap_pairs']:
            raise ValueError('Pair total mismatch')
        value['overlap_root_pairs']=len({tuple(sorted((r['ego_root'],r['other_root']))) for r in selected if r['gap_m']<0})
        value['opposing_overlap_root_pairs']=sum(r['gap_m']<0 and r['opposing'] for r in selected)
    return byphase,items,dict(scope='all_assigned' if expanded else 'assigned_intersecting_open_phases',
                              checked_four_tick_samples=len(expected),phase_ticks={k:v['occupied_ticks'] for k,v in byphase.items()})
