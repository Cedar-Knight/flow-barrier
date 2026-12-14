"""Verify both native detectors against the same game positions.

This script only reads a finished SHOW_TEST run. A 2.0-style speed replay on
the 2.1 positions is a counterfactual sensor diagnostic only. It cannot claim
the travel-time difference of a separate game.
"""
import argparse
import csv
import json
from collections import Counter,defaultdict
from pathlib import Path
import struct
import sys

from generate import ROOT,BASE,WORK,RENEWED,sha
sys.path.insert(0,str(ROOT))
from regional.show.verify import check,check_session,allocation
from regional.control.messages import Local


def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)


def to32(v):return struct.unpack('f',struct.pack('f',float(v)))[0]


def reconstruct(path,a):
    trips={t['id']:t for t in a['trips'] if t['policy']=='tidal'}
    timelines=defaultdict(list)
    blocks=defaultdict(Counter)
    nonzero=Counter()
    for r in rows(path/'cadence.csv'):
        t,k,d=int(r['t']),int(r['trip']),int(r['d'])
        x=to32(r['x'])
        item=trips[k]
        check(item['direction']==d and item['spawn']<=t<=item['retire'],'mismatched vehicle')
        steps=timelines[k]
        if steps:
            check(t==steps[-1][0]+1,'missing physical frame')
            prior=steps[-1][1]
            if abs(prior-x)>.001:nonzero[k,t]=1
            tick=((t+127)//128)*128
            width=allocation(a['changes'],t-1)
            sign=1-2*d
            for site,origin in enumerate((-52,52)):
                b=blocks[tick,site,d]
                start=sign*to32(prior-origin)
                stop=sign*to32(x-origin)
                if start<-12<=stop:b['in']+=1
                if start<12<=stop:b['out']+=1
                if -12<=stop<12:
                    check(len(steps)>=16,'insufficient speed history')
                    v=abs(to32(x-steps[-16][1]))/16
                    old=max(0.,stop-start)
                    b['stock']+=1
                    b['stopped']+=v<.10
                    b['old_halt']+=old<.10
                    b['false_stops']+=int(old<.10<=v)
                    b['missed_stops']+=int(v<.10<=old)
                    b['ratio']+=min(1,v/.55)
                    b['old_ratio']+=min(1,old/.55)
                    b['occ']+=1./((width if d==0 else 4-width)*4)
        steps.append((t,x))
    check(set(timelines)==set(trips),'missing journeys')
    period=Counter()
    for k,track in timelines.items():
        sign=1-2*trips[k]['direction']
        check(track[0][1]*sign<-64 and track[-1][1]*sign>64,'portals')
        check(next(t for t,x in track if x*sign>=0)==trips[k]['center'],'center line')
        times=[t for t,x in track if nonzero[k,t] and abs(x)<70]
        period.update(b-a for a,b in zip(times,times[1:]))
    comparisons=[];diff=0
    with Local() as secondary:
        secondary.reset(1,5,[4,4],[1.8,1.8])
        for i,row in enumerate(a['votes']):
            t=row['t']
            records=a['stations'][4*i:4*i+4]
            packet=[]
            for r in records:
                site,d=r['station'],r['direction']
                b=blocks[t,site,d]
                n=b['stock']
                speed=b['ratio']/n if n else 1
                halt=b['stopped']/n if n else 0
                old=b['old_ratio']/n if n else 1
                prev=b['old_halt']/n if n else 0
                check((b['in'],b['out'])==(r['inbound'],r['outbound']),'loop chronology')
                occupancy=min(1,b['occ']/128)
                for x,y in ((speed,r['speed_ratio']),(occupancy,r['occupancy']),(halt,r['stopped'])):
                    check(abs(x-y)<1e-6,'sampling or speed mismatch')
                packet.append((3+site,d,b['in']/5,b['out']/5,old,occupancy,prev,1.))
                comparisons.append([path.name,t,site,d,n,b['old_halt'],b['stopped'],old,speed,b['false_stops'],b['missed_stops']])
            response=secondary.observe(row['width'],row['width'],packet)
            rec=2+response.west if response.west==response.east else 2
            diff+=int(rec!=row['proposal'])
    return comparisons,dict(period=dict(period),changed_votes=diff,rows=sum(map(len,timelines.values())),
         ticks=len(a['votes']),stations=len(comparisons),samples=sum(c[4] for c in comparisons),
         old_slow=sum(c[5] for c in comparisons),corrected_slow=sum(c[6] for c in comparisons),
         false_stops=sum(c[9] for c in comparisons),missed_stops=sum(c[10] for c in comparisons))


def check_all(source,out,build=BASE):
    runs=check_session(source,negative=True)
    stamps=list(rows(source/'build-id.csv'))
    check(all(sha(build/r['name'])==r['sha256'].lower() for r in stamps if r['name'].startswith('regional/')),'sources changed')
    scores={};allrows=[]
    for path,a in zip(sorted(source.glob('run-*')),runs,strict=True):
        comparisons,s=reconstruct(path,a)
        allrows.extend(comparisons)
        fix,tidal=a['result']
        gain=1-tidal['total_frames']/fix['total_frames']
        cfg=a['setup'][0]
        op='out' if cfg['profile']=='Morning' else 'in'
        s.update(setup=cfg,record={p.name:sha(p) for p in sorted(path.glob('*.csv'))},fixed=fix,tidal=tidal,
              saving=gain,opposite_mean=None if cfg['profile']=='Balanced' else tidal[op+'_frames']/fix[op+'_frames']-1)
        scores[path.name]=s
        print(path.name,s['period'],s['old_slow'],s['corrected_slow'],s['changed_votes'])
    check(len(scores)==12,'require all twelve cells')
    out.mkdir(exist_ok=False,parents=True)
    with (out/'velocity.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow('run tick station direction samples slow1 slow16 speed1 speed16 false_stops missed_stops'.split())
        w.writerows(allrows)
    report=dict(source=source.name,assembly=stamps[0]['sha256'],stamp=sha(source/'build-id.csv'),runs=scores,
                manifest=sha(build/'sources.json'),velocity=sha(out/'velocity.csv'))
    (out/'results.json').write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+'\n',encoding='ascii',newline='\n')


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('name')
    cli.add_argument('out',type=Path)
    cli.add_argument('--fresh',action='store_true')
    args=cli.parse_args()
    build=RENEWED if args.fresh else BASE
    check_all(build/'build/regional/show'/args.name,args.out,build)
