"""Recompute SUMO trip and switching metrics and replay controller messages."""
from collections import defaultdict
from pathlib import Path
import argparse
import csv
import gzip
import hashlib
import json

from messages import Local
from sumo_bridge import HOLD,DEVELOP,RULES,region,check,digest
import xml.etree.ElementTree as ET


def validate_network(path):
    tree=ET.parse(path)
    pairs=[('in_2','out_1'),('in_1','out_2')]
    lanes={l.get('id'):l for l in tree.findall('edge/lane')}
    for a,b in pairs:
        check(lanes[a].get('shape').split()==lanes[b].get('shape').split()[::-1],'Opposing geometries')
    states=[(float(p.get('duration')),p.get('state')) for p in tree.findall('tlLogic[@id="J"]/phase')]
    check(states==[(36.,'GGrGGG'),(3.,'yyryyy'),(1.,'rrrrrr'),(16.,'rrGrrr'),(3.,'rryrrr'),(1.,'rrrrrr')],'Signal schedule')
    check(all(a.get('from')!='out' or a.get('fromLane')!='2' for a in tree.findall('connection')),'Unintended outbound loan')


def decisions(server,path,r):
    policy=r['policy']
    if policy in region.RULES:
        check(not r['message_sha'] and not path.exists(),'Unexpected legacy messages')
        return None
    check(digest(path)==r['message_sha'],'Message hash')
    journal=gzip.open(path,'rt',encoding='ascii').read().splitlines()
    check(len(journal)==105 and journal[0]=='INIT 1 15 78,19,26 39,10,14','Wrong policy schema')
    check(server.ask(journal[0])=='OK','Initialization')
    approved=set()
    for step,line in enumerate(journal[1:],1):
        clock,fields,answer=line.split('|')
        check(int(clock)==step*15 and server.ask(fields)==answer,'Message replay')
        sites=[a.split(',') for a in fields.split()[2:]]
        allowed={(3,0),(3,1),(4,0),(4,1)}
        if policy in ('exit','side'):allowed.add((5,0))
        if policy=='side':allowed.add((2,0))
        check(len(sites)==len(allowed) and all(len(a)==8 for a in sites) and
              {(int(a[0]),int(a[1])) for a in sites}==allowed,'Unplanned observation channel')
        if 120<=int(clock)<1560 and int(clock)%60==0 and answer.startswith('1,'):
            approved.add(int(clock))
    return approved


def expected_start(last,layout,approved):
    # pilot.simulate refreshes the target every minute, including while another
    # transfer is draining. A pending transfer must finish first. The next
    # command can start on that very tick, under the latest sampled target.
    tick=int(last//60)*60
    while tick<=max(1560,last):
        target=3 if tick in approved else 2
        if target!=layout:return max(tick,last)
        tick+=60
    return None


def transfers(r,approved):
    before=2
    log=r['trace'].split('|') if r['trace'] else []
    check(len(log)==int(r['changes']),'Transfer count')
    last=0.
    for event in log:
        times,opened=event.split('=')
        start,finish=map(float,times.split('>'))
        new=int(opened)
        check(new==5-before and start>=last and finish-start>=5,'Clearance trace')
        check(start*2==int(start*2) and finish*2==int(finish*2),'Sub-tick operation')
        if approved is not None:
            check(start==expected_start(last,before,approved),'Unexpected or delayed command')
        before=new
        last=finish
    check(before==2,'No restoration')
    if approved is not None:
        check(expected_start(last,before,approved) is None,'Missing command')


def validate(folder,holdout):
    validate_network(folder/'regional.net.xml')
    with (folder/'runs.csv').open(encoding='ascii') as f:rows=list(csv.DictReader(f))
    cases={(k,seed,p) for k in region.SCENES for seed in (HOLD if holdout else DEVELOP) for p in RULES}
    total=switches=replay=0
    with Local() as pipe:
        for r in rows:
            key=(r['scene'],int(r['seed']),r['policy'])
            cases.remove(key)
            name=f'{key[0]}-{key[1]}.{key[2]}'
            requests=region.traffic(key[0],key[1])
            check(hashlib.sha256(region.xml_routes(requests)).hexdigest()==r['route_sha'],'Demand hash')
            file=folder/(name+'.csv.gz')
            check(digest(file)==r['trip_sha'],'Ledger hash')
            times=defaultdict(list);wait=0.
            with gzip.open(file,'rt') as stream:
                records=list(csv.DictReader(stream))
            check(len(records)==len(requests)==int(r['requested'])==int(r['arrived']),'Unserved')
            for (release,_,vid),q in zip(requests,records):
                t,j,b=(int(q[c]) for c in ['request_tick','enter_tick','exit_tick'])
                check(t==release and q['car']==vid and 0<=t<=j<b,'Trip chronology')
                times[vid[0]].append((b-t)*.5)
                wait+=(j-t)*.5
            for stream,elapsed in times.items():
                elapsed.sort()
                check(float(r[stream+'_s'])==sum(elapsed) and int(r[stream+'_n'])==len(elapsed)
                      and float(r[stream+'_p95'])==elapsed[(95*len(elapsed)-1)//100],'Time by stream')
            check(sum(map(sum,times.values()))==float(r['total_s']) and
                  round(wait/len(records),3)==float(r['entry_wait_s']),'Total or admission time')
            allowed=decisions(pipe,folder/(name+'.messages.gz'),r)
            transfers(r,allowed)
            total+=len(requests);switches+=int(r['changes'])
            if allowed is not None:replay+=104
    check(not cases,'Missing arms')
    return dict(arms=len(rows),trips=total,transfers=switches,replayed=replay,
                network=digest(folder/'regional.net.xml'),rows=digest(folder/'runs.csv'))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('--holdout',action='store_true')
    ap.add_argument('--out',type=Path)
    a=ap.parse_args()
    result=validate(a.folder,a.holdout)
    print(result)
    if a.out:
        a.out.parent.mkdir(parents=True,exist_ok=True)
        a.out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='ascii',newline='\n')
