"""Independent microscopic check using the original connected SUMO network.

The original interlock and validation stay in study/model/region.py and
docs/evidence/sumo-pilot/pilot.py. The new controller runs in another process.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from collections import deque
import argparse
import csv
import gzip
import hashlib
import io
import sys
import tempfile
import time

from messages import Local
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE.parent/'study/model'))
import region

def check(ok,why):
    if not ok:raise ValueError(why)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


sim=region.sim
DEVELOP=(311,312)
HOLD=tuple(range(2711,2723))
RULES=('fixed','clock','local','region','two','exit','side')
PERIOD=15
DT=.5


class Meter:
    """A single virtual edge detector. Discard IDs at the detector boundary."""
    def __init__(self,link,site,direction,space):
        self.key=link
        self.site=site
        self.direction=direction
        self.space=space
        self.previous=set()
        self.reset()

    def reset(self):
        self.inputs=self.outputs=self.speeds=self.vehicles=self.full=self.stopped=self.steps=0

    def collect(self,lanes):
        local=set(sim.edge.getLastStepVehicleIDs(self.key))
        self.inputs+=len(local-self.previous)
        self.outputs+=len(self.previous-local)
        self.previous=local
        self.vehicles+=len(local)
        self.full+=min(1,len(local)/(lanes*self.space))
        self.steps+=1
        if local:
            self.speeds+=max(0,min(1,sim.edge.getLastStepMeanSpeed(self.key)/15))*len(local)
            self.stopped+=sim.edge.getLastStepHaltingNumber(self.key)

    def close(self):
        check(self.steps==PERIOD/DT,'Missing station reading')
        moving=self.speeds/self.vehicles if self.vehicles else 1.
        output=(self.site,self.direction,self.inputs/PERIOD,self.outputs/PERIOD,moving,
                self.full/self.steps,self.stopped/max(1,self.vehicles),1)
        self.reset()
        return output


class DistrictLink:
    # These functions implement the engine-side interlock, including permissions for
    # already admitted drivers, and isolated post-step instrumentation.
    groups=region.Monitor.groups
    clearance_limit=region.Monitor.clearance_limit
    close_entry=region.Monitor.close_entry
    before_step=region.Monitor.before_step

    def __init__(self,pipe,rule,speed):
        self.pipe=pipe;self.rule=rule;self.speed=speed
        self.max_b=self.max_halt=self.b_halt=self.c_halt=self.spill=self.max_c=0
        self.readings=deque(maxlen=120)
        self.active_ids=set()
        self.meters=[Meter('in',3,0,78),Meter('out',3,1,78),
                     Meter('B',4,0,19),Meter('return',4,1,46)]
        if rule in ('exit','side'):self.meters.append(Meter('exit',5,0,26))
        if rule=='side':self.meters.append(Meter('C',2,0,43))
        self.pipe.reset(1,PERIOD,[78,19,26],[39,10,14])
        self.journal=[pipe.start]
        self.west=2
        self.last=None

    def after_step(self,t):
        region.Monitor.after_step(self,t)
        if t>region.END:return
        for m in self.meters:
            lanes={'in':self.west,'out':4-self.west,'B':3,'exit':2,'return':2,'C':1}[m.key]
            m.collect(lanes)
        if t%PERIOD==0:
            self.last=self.pipe.observe(self.west,2,[m.close() for m in self.meters])
            self.journal.append(str(int(t))+'|'+self.pipe.line+'|'+self.pipe.response)

    def __call__(self,t,_past,layout):
        # Only the west strip is reversible in the microscopic network. The original
        # actuator can apply an inbound loan or neutral once per minute.
        self.west=layout
        if t<120 or self.last is None:return 2
        return 3 if self.last.west==1 else 2


def run_job(job):
    network,out,kind,seed,policies=job
    demand=region.traffic(kind,seed)
    routes=region.xml_routes(demand)
    route_sha=hashlib.sha256(routes).hexdigest()
    result=[]
    with tempfile.TemporaryDirectory() as tmp,Local() as pipe:
        road=Path(tmp)/'regional.net.xml'
        road.write_bytes(network)
        journey=road.with_name('demand.rou.xml')
        journey.write_bytes(routes)
        for rule in policies:
            speed=4. if kind=='limited' else 15.
            base=rule in region.RULES
            control=region.Monitor(demand,rule,speed) if base else DistrictLink(pipe,rule,speed)
            score,entered,arrived=region.pilot.run(road,journey,demand,seed,rule,end=region.END,
                                                    controller=control,return_events=True)
            check(len(entered)==len(arrived)==len(demand),'Trip loss')
            name=f'{kind}-{seed}.{rule}'
            buf=io.StringIO()
            writer=csv.writer(buf,lineterminator='\n')
            writer.writerow(['car','request_tick','enter_tick','exit_tick'])
            for tick,_,vid in demand:
                writer.writerow([vid,tick,int(2*entered[vid]),int(2*arrived[vid])])
            book=out/(name+'.csv.gz')
            book.write_bytes(gzip.compress(buf.getvalue().encode('ascii'),mtime=0))
            record_sha=''
            if not base:
                journal=out/(name+'.messages.gz')
                journal.write_bytes(gzip.compress(('\n'.join(control.journal)+'\n').encode('ascii'),mtime=0))
                record_sha=digest(journal)
            r=dict(scene=kind,seed=seed,policy=rule,route_sha=route_sha,trip_sha=digest(book),
                   message_sha=record_sha,borrowed=len(control.active_ids),b_busy_s=control.spill,
                   b_wait_s=control.b_halt,c_wait_s=control.c_halt,exit_speed=speed)
            r.update(score)
            for category in 'ARC':
                times=sorted(arrived[vid]-tick*DT for tick,_,vid in demand if vid[0]==category)
                r[category+'_n']=len(times)
                r[category+'_s']=sum(times)
                r[category+'_p95']=times[(len(times)*95-1)//100]
            check(sum(r[k+'_s'] for k in 'ARC')==r['total_s'],'Time not conserved')
            result.append(r)
    return result


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('out',type=Path)
    ap.add_argument('--holdout',action='store_true')
    ap.add_argument('--workers',type=int,default=4)
    ap.add_argument('--rules',nargs='+',choices=RULES,default=RULES)
    args=ap.parse_args()
    seeds=HOLD if args.holdout else DEVELOP
    check(sim.getVersion()[1]=='SUMO 1.29.0','Check installed SUMO version')
    check(not args.out.exists(),'Choose a fresh output folder')
    args.out.mkdir(parents=True)
    network=region.make_net(16)
    (args.out/'regional.net.xml').write_bytes(network)
    jobs=[(network,args.out,kind,s,args.rules) for s in seeds for kind in region.SCENES]
    rows=[]
    started=time.monotonic()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i,scores in enumerate(pool.map(run_job,jobs)):
            rows.extend(scores)
            if i%4==3:print('Finished',i+1,'of',len(jobs),round(time.monotonic()-started,1),'s',flush=True)
    with (args.out/'runs.csv').open('w',encoding='ascii',newline='') as f:
        writer=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    for kind in region.SCENES:
        sample=[r for r in rows if r['scene']==kind]
        ref=sum(r['total_s'] for r in sample if r['policy']==args.rules[0])
        for rule in args.rules:
            group=[r for r in sample if r['policy']==rule]
            cost=sum(r['total_s'] for r in group)
            print(kind,rule,round(100*(1-cost/ref),2),'%',sum(r['changes'] for r in group),'changes',
                  sum(r['borrowed'] for r in group),'on extra lane')


if __name__=='__main__':main()
