"""Audit the sixth map survey. Read-only and independent of the camera program.

Use only Python 3.10+ to check the local survey inventory and the two flows,
slow readings and downstream signal at every ranked site. With NumPy, --geometry
also replays all road exclusions, positions and the original lifecycle audit.
"""
from __future__ import annotations

import argparse
from collections import Counter,defaultdict
from pathlib import Path
import struct
import sys
from trial import REG,OUTPUT,RANK,SURVEY,locked,records,ensure,digest,encode,put,render_positions

sys.path.insert(0,str(REG/'graph'))
from diagnostics import inspect_log

SAMPLE=struct.Struct('<HHIHBBHIBBHIiiBB')
PROOF=OUTPUT/'selection.json'
TABLES=('segments','nodes','lanes','turns')
EXTRA=['census.csv','terminals.csv','life.csv','turns.csv']+[s+'-end.csv' for s in TABLES]


def reproduce(folder=SURVEY):
    config=locked()
    for f,h in config['survey'].items():
        ensure(digest(folder/f)==h,'survey evidence changed '+f)
    for f in TABLES:
        ensure(digest(folder/(f+'.csv'))==digest(folder/(f+'-end.csv')),'road inventory changed '+f)
    count=records(folder/'census.csv')
    ensure([int(x['tick']) for x in count]==list(range(0,4097,8)),'missing time step')
    ensure(len({int(x['game_frame'])-int(x['tick']) for x in count})==1,'inconsistent simulation clock')
    runtime=defaultdict(set)
    delays=Counter()
    ticks=Counter()
    tracked=Counter()
    slow=Counter()
    generations=set()
    last=(-1,-1)
    for r in SAMPLE.iter_unpack((folder/'cars.bin').read_bytes()):
        t,vehicle,identity,seg,slot,_,v=r[:7]
        ensure((t,vehicle)>last and t%8==0 and t<=4096,'record order')
        last=t,vehicle
        generations.add(identity)
        ticks[t]+=1
        tracked[t]+=int(seg>0)
        slow[t]+=int(v<10)
        if t<4096:
            runtime[seg,slot].add(identity)
            delays[seg,slot]+=int(v<10)
    for row in count:
        t=int(row['tick'])
        ensure([ticks[t],tracked[t],slow[t]]==[int(row[k]) for k in ('vehicles','tracked','stationary')],'census totals')
    roads={r['segment']:r for r in records(folder/'segments.csv')}
    nodes={r['node']:r for r in records(folder/'nodes.csv')}
    lanes=defaultdict(list)
    for lane in records(folder/'lanes.csv'):
        if int(lane['passenger']):
            lanes[lane['segment']].append(lane)
    sites=records(RANK)
    for row in sites:
        seg=row['segment']
        way=roads[seg]
        entries=lanes[seg]
        ensure(len(entries)==int(row['lanes']),'candidate lanes')
        for attr,slow_attr,d in [('forward','slow_f','a'),('reverse','slow_r','b')]:
            ids=[(int(seg),int(r['slot'])) for r in entries if r['a']==way[d]]
            ensure(len(ids)*2==len(entries),'lane asymmetry')
            ensure(sum(len(runtime[k]) for k in ids)==int(row[attr]),'lane flow')
            ensure(sum(delays[k] for k in ids)==int(row[slow_attr]),'slow readings')
        ensure(nodes[way['b']]['lights']==row['lights'],'downstream signal')
    ensure([int(r['segment']) for r in sites[:3]]==[r['segment'] for r in config['pairs']],'different sites')
    return dict(network={s:len(records(folder/(s+'.csv'))) for s in TABLES},
         samples=len(count),mobile_readings=sum(ticks.values()),observed_generations=len(generations),
         candidates=len(sites),top=[int(r['segment']) for r in sites[:3]],
         extra={k:digest(folder/k) for k in EXTRA})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--geometry',action='store_true')
    args=parser.parse_args()
    val=reproduce()
    if args.geometry or args.write:
        from records import read_vehicles,validate
        life=validate(SURVEY,read_vehicles(SURVEY))
        ensure(render_positions(SURVEY).encode('utf8')==RANK.read_bytes(),'candidate list changed')
        print('Full ranking reproduced',life)
    if args.write:
        diags=dict(inspect_log(SURVEY))
        ensure(not any(list(diags['before_shutdown'].values())[:5]),'check survey log')
        put(PROOF,encode(dict(survey=val,lifecycle=life,log=diags,log_sha256=digest(SURVEY/'player.log'))))
    from trial import read
    saved=read(PROOF)
    ensure(saved['survey']==val,'selection evidence')
    if args.geometry:
        ensure(saved['lifecycle']==life,'lifecycle check')
    print(val['network'],val['mobile_readings'],'observations,',val['candidates'],'candidates,',val['top'])


if __name__=='__main__':
    main()
