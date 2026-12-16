"""Retrospective comparison only. This program runs after the game and sensor exit.
The eight-tick observer supplies a planar, discrete reference, not pixel labels.
"""
import argparse
from collections import defaultdict
from pathlib import Path
import sys
import numpy as np
from metrics import RUNS,EVID,check,rows,save,to_json
from audit import read_vehicles
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'vision'))
from window import pressure,vote

def reference(cars,pose,length):
    # Reuse the survey's planar road frame. No use of bounding boxes to
    # decide that a real car exists. Near the ends of a road targeting may
    # have advanced, so do not condition on a current assigned slot.
    x0,z0,fx,fz=map(float,(pose[k] for k in ('x','z','dx','dz')))
    scale=np.hypot(fx,fz);fx/=scale;fz/=scale
    choose=(np.abs(cars['x10']-int(x0*10))<600)&(np.abs(cars['z10']-int(z0*10))<600)
    relevant=cars[choose]
    dx=relevant['x10']/10-x0;dz=relevant['z10']/10-z0
    x=dx*fz-dz*fx
    z=dx*fx+dz*fz
    last={};entry={};done=set();events=[[],[]]
    counts=np.zeros((length//8+1,2,2),float)
    for j in np.flatnonzero((np.abs(x)<=9)&(z>2)&(z<=52)):
        v=relevant[j]
        t=int(v['t']);ident=int(v['identity']);pos=z[j]
        side=0 if x[j]>0 else 1
        old=last.get(ident)
        last[ident]=t,pos,side
        if 14<=pos<40:
            counts[t//8,side,0]+=1
            # Positions may be sample-and-hold at the engine's update cadence.
            # Use the exact observer's near-stop label for a conservative comparison.
            if v['v100']<10:counts[t//8,side,1]+=1
        if old is None or t-old[0]!=8 or old[2]!=side:
            entry.pop(ident,None)
            continue
        s=1 if side==0 else -1
        for gate in (20.,30.) if s==1 else (30.,20.):
            if not (s*(old[1]-gate)<0<=s*(pos-gate)):continue
            when=old[0]+8*(gate-old[1])/(pos-old[1])
            if (gate==20.)==(side==0):entry[ident]=when
            elif ident in entry and (ident,side) not in done:
                events[side].append(when)
                done.add((ident,side));entry.pop(ident)
    return counts,events

def evaluate(folder,estimates=None,*,sources=None):
    budgets,w=(folder/'optics.txt').read_text().splitlines()[:2]
    budgets=list(map(int,budgets.split(',')));w=int(w)
    poses=list(rows(folder/'poses.csv'))
    cars=read_vehicles(folder)
    metrics=defaultdict(list)
    source=rows(folder/'optical.csv') if estimates is None else estimates
    for r in source:metrics[int(r['round']),int(r['site'])].append(r)
    out=[]
    for i,pose in enumerate(poses):
        counts,events=reference(cars,pose,len(budgets)*w)
        for b,budget in enumerate(budgets,1):
            if i>=budget:continue
            estimates=metrics[b,i]
            for t in range((b-1)*w+384,b*w+1,128):
                available=[s for s in estimates if float(s['t'])<=t and int(s['complete_tick'])<=t]
                image=available[-1] if available else None
                valid=bool(image and t-float(image['t'])<=28 and float(image['valid'])>=104 and
                           float(image['gap'])<=21 and float(image['model_ms'])>=0)
                if sources is not None:sources[b,i,t]=image
                ground=[];measured=[]
                data=[]
                for side,name in enumerate(('f','b')):
                    volume=sum(t-128<e<=t for e in events[side])
                    stock,stopped=counts[(t-128)//8:t//8,side].mean(axis=0)
                    ground.append(pressure(2*volume,stock,stopped))
                    v=est=slow=None
                    if valid:
                        v=int(image['pairs_'+name])
                        est=float(image['stock_'+name])
                        slow=est*float(image['stopped_'+name])
                        measured.append(pressure(2*v,est,slow))
                    data.append(dict(run=folder.name,block=b,budget=budget,site=i,segment=pose['segment'],end=t,side=name,
                        usable=int(valid),truth_pairs=volume,rgb_pairs=v,truth_stock=stock,rgb_stock=est,
                        truth_stopped=stopped,rgb_slow=slow))
                for item in data:
                    item.update(ref_vote=vote(*ground),rgb_vote=vote(*measured) if valid else None)
                    out.append(item)
    return out

def summary(data):
    group=defaultdict(list)
    for r in data:group[r['run'],r['block'],r['budget']].append(r)
    for (run,b,n),raw in group.items():
        good=[r for r in raw if r['usable']]
        all_votes=[r for r in raw if r['side']=='f']
        votes=[r for r in good if r['side']=='f']
        act=[r for r in votes if r['ref_vote']]
        support=sum(bool(r['ref_vote']) for r in all_votes)
        check(len(raw)==2*len(all_votes) and len(good)==2*len(votes),'Directional coverage')
        check(all(bool(r['usable'])==(r['rgb_vote'] is not None) for r in raw),'Missing prediction leaked into decision')
        def mae(a,b):
            return round(float(np.mean([abs(r[a]-r[b]) for r in good])),4) if good else None
        def agree(votes):
            return sum(r['ref_vote']==r['rgb_vote'] for r in votes)
        yield dict(run=run,block=b,budget=n,windows=len(raw)//2,valid=len(good)//2,ref_pairs=sum(r['truth_pairs'] for r in good),
            rgb_pairs=sum(r['rgb_pairs'] for r in good),ref_pairs_all=sum(r['truth_pairs'] for r in raw),
            counts_mae=mae('rgb_pairs','truth_pairs'),stock_mae=mae('rgb_stock','truth_stock'),
            slow_proxy_mae=mae('rgb_slow','truth_stopped'),agreement=agree(votes),
            active=len(act),correct_active=agree(act),false_actions=sum(not r['ref_vote'] and bool(r['rgb_vote']) for r in votes),
            reverse_calls=sum(r['ref_vote']==-r['rgb_vote'] for r in act),
            neutral_misses=sum(not r['rgb_vote'] for r in act),active_all=support,
            unavailable_active=support-len(act),no_reading=len(all_votes)-len(votes))

def main():
    cmd=argparse.ArgumentParser()
    cmd.add_argument('names',nargs='+')
    cmd.add_argument('--out',type=Path,default=EVID/'eyes')
    opt=cmd.parse_args()
    data=[]
    for k in opt.names:data.extend(evaluate(RUNS/k))
    stats=list(summary(data))
    for s in stats:print(s)
    save(opt.out,'comparison.csv',data)
    save(opt.out,'accuracy.csv',stats)

if __name__=='__main__':main()
