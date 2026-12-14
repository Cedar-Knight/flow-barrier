"""Run every camera site and pair on the same recorded traffic and clocks.

This is a conditional, post-registration diagnostic. Predictions are made
before the held reference commands are read. It estimates no travel times.
"""
from __future__ import annotations
import argparse
import csv
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import io
import json
from pathlib import Path
from replicate import DATA,HERE,PROFILES,ensure,read,rows,ints,fingerprint
from ballots import Rule,STEP,END,POSITIONS,SITES,decide,feed

PLAN=HERE/'matrix.json'
OUT=HERE/'evidence'
ALL=tuple(sorted(POSITIONS))
RIGS=tuple(x for count in (1,2,5) for x in combinations(ALL,count))
NAMES=tuple('_'.join(map(str,r)) for r in RIGS)
CENTRE=NAMES.index('0')
EXTREMES=NAMES.index('-36_36')
TARGETS=OUT/'subset-ticks.csv'
REPORT=OUT/'subsets.json'


@dataclass(frozen=True)
class Input:
    tick:int
    width:int
    moving:bool
    packets:tuple


@dataclass(frozen=True)
class Call:
    tick:int
    width:int
    mask:int
    targets:tuple


def stream(home,channels,n):
    # The only additional inputs beyond the public packets are shutter
    # selection and current actuator state. Read no future target columns.
    st=rows(home/'votes.csv')
    states=rows(home/'decisions.csv')
    for step,(a,b) in enumerate(zip(states,st,strict=True)):
        tick,width,moving=ints(a,'frame width moving')
        ensure(tick==step*STEP==int(b['t']) and width in (1,2,3) and moving in (0,1),'timeline')
        if tick>=END:return
        packets=[]
        for j,name in enumerate(SITES):
            at=b[name+'_at']
            packets.append((float(at),channels[n,j][at]) if at else (None,None))
        yield Input(tick,width,bool(moving),tuple(packets))


def proposals(frames,rigs=RIGS):
    # Local memory and votes are independent at each site. For a pair,
    # downstream is the east member for inbound and west for outbound.
    selected=sorted(set().union(*rigs))
    rules={x:Rule() for x in selected}
    order={x:POSITIONS.index(x) for x in selected}
    # For the five-site rule the first two positions are the outer endpoints.
    sequence=[POSITIONS if len(c)==5 else c for c in rigs]
    for f in frames:
        votes={}
        for x in selected:
            t,packet=f.packets[order[x]]
            votes[x]=rules[x].assess(f.tick,t,packet,f.width,f.moving)
        if not f.tick or f.moving:continue
        targets=[];valid=0
        for j,locations in enumerate(sequence):
            ok,goal,_=decide([votes[x] for x in locations],f.width,False)
            if ok:valid|=1<<j
            ensure(ok or goal==f.width,'unobserved action')
            targets.append(goal)
        yield Call(f.tick,f.width,valid,tuple(targets))


def capture(block):
    directory=DATA/block['name']
    proof=read(directory/'verified.json')[block['name']]
    ensure(fingerprint(directory/'optical.csv')==proof['optical'],'different sensor data')
    source=feed(directory)
    forecasts={}
    spec={}
    for i,(case,run) in enumerate(zip(block['cases'],proof['rounds'],strict=True),1):
        if case['method']!='array':continue
        p=case['profile']
        ensure((run['number'],run['profile'],run['sites'],run['measurement'])==(i,p,5,'camera'),'wrong rig')
        home=directory/f'run-{i:02d}-{p}'
        for fn in ('votes','decisions'):ensure(fingerprint(home/(fn+'.csv'))==run['files'][fn],'clock change')
        observations=list(stream(home,source,i))
        ensure(len(observations)==END//STEP,'missing opportunity')
        forecasts[i]=list(proposals(observations))
        spec[i]=p
        # Blind the same replay to every unused packet. Requiring this to
        # match catches accidental dependence on the suppressed inputs.
        for j,group in enumerate(RIGS[:-1]):
            isolated=[Input(e.tick,e.width,e.moving,tuple(packet if x in group else None
                        for x,packet in zip(POSITIONS,e.packets,strict=True))) for e in observations]
            for a,b in zip(proposals(isolated,(group,)),forecasts[i],strict=True):
                ensure((a.tick,a.width,a.mask,a.targets[0])==(b.tick,b.width,(b.mask>>j)&1,b.targets[j]),'hidden inputs')
    ensure(sorted(spec.values())==sorted(PROFILES),'missing dense profiles')
    # Only here does the scorer read the separately reconstructed targets.
    path=directory/'shutter'
    summary=read(path/'summary.json')
    ensure(summary['source']['optical.csv']==proof['optical'],'reference selection')
    ensure(summary['files']['commands.csv']==fingerprint(path/'commands.csv'),'command audit')
    record=[]
    commands=rows(path/'commands.csv')
    for i,calls in forecasts.items():
        refs=[r for r in commands if int(r['round'])==i and int(r['include'])]
        for a,r in zip(calls,refs,strict=True):
            ensure((a.tick,a.width,a.targets[-1],a.mask>>(len(RIGS)-1))==ints(r,'t width live live_usable'),'live signal')
            ensure(r['source']=='sensor','transfer not excluded')
            actual=int(r['truth'])
            ensure(actual in (1,2,3) and (int(r['truth_usable']) or actual==a.width),'reference semantics')
            record.append((block['index'],block['seed'],block['name'],i,spec[i],a.tick,a.width,
                           int(r['truth_usable']),actual,a.mask,*a.targets))
        b=summary['rounds'][str(i)]
        m=scores([r for r in record if r[3]==i],len(RIGS)-1)
        ensure(all(m[k]==b[k] for k in ('changes','requests','trials','agreed','matched')),'aggregate semantics')
    return record,dict(verified=fingerprint(directory/'verified.json'),shutter=fingerprint(path/'summary.json'))


def scores(records,idx):
    keys=[idx]*len(records) if type(idx)==int else idx
    changes=matched=requests=agreed=valid=wrong=first=last=0
    for r,j in zip(records,keys,strict=True):
        w,ref,guess=r[6],r[8],r[10+j]
        changes+=ref!=w
        valid+=(r[9]>>j)&1
        requests+=guess!=w
        agreed+=ref==guess
        wrong+=ref!=w and guess!=w and ref!=guess
        if ref==guess and ref!=w:
            matched+=1
            first+=w==2
            last+=w!=2
    n=len(records)
    ensure(n>0 and n-agreed==changes+requests-2*matched-wrong,'call balance')
    f=changes+requests
    return dict(trials=n,agreed=agreed,usable=valid,changes=changes,requests=requests,matched=matched,
                starts=first,returns=last,extra=requests-matched,missed=changes-matched,wrong=wrong,
                f1=2*matched/f if f else None)


def marginal(records,before,after):
    won=lost=avoided=added=0
    for r in records:
        w,y,r0,r1=r[6],r[8],r[10+before],r[10+after]
        a0=y==r0 and y!=w
        a1=y==r1 and y!=w
        b0=r0!=w and r0!=y
        b1=r1!=w and r1!=y
        won+=a1 and not a0
        lost+=a0 and not a1
        avoided+=b0 and not b1
        added+=b1 and not b0
    return dict(first=before,second=after,won=won,lost=lost,avoided=avoided,added=added)


def choose(training,size):
    def key(j):
        v=scores(training,j)
        loc=RIGS[j]
        f=Fraction(v['matched']*2,max(1,v['requests']+v['changes']))
        return -f,-v['agreed'],-(loc[-1]-loc[0]),abs(sum(loc)),loc
    return min((i for i,r in enumerate(RIGS) if len(r)==size),key=key)


def folds(records,n,size):
    chosen=[]
    for held in range(1,n+1):
        training=[x for x in records if x[0]!=held]
        ensure(len({x[0] for x in training})==n-1,'split')
        chosen.append(choose(training,size))
    by=[chosen[r[0]-1] for r in records]
    return dict(count=size,selected=chosen,score=scores(records,by))


def summary(n):
    proof={}
    records=[]
    for block in read(PLAN)['jobs']:
        if block['index']<=n and any(c['method']=='array' for c in block['cases']):
            samples,stamp=capture(block)
            records.extend(samples);proof[block['name']]=stamp
    ensure(len(proof)==n and len({(r[0],r[4]) for r in records})==n*3,'incomplete')
    ensure(len({(r[0],r[4],r[5]) for r in records})==len(records),'duplicate clock')
    data=io.StringIO(newline='')
    writer=csv.writer(data,lineterminator='\n')
    writer.writerow('block seed session round profile tick width reference_usable reference usable_mask'.split()+
                     ['target_'+k for k in NAMES])
    writer.writerows(records)
    coded=data.getvalue().encode('ascii')
    values=[]
    for ix,rig in enumerate(RIGS):
        item=dict(index=ix,sites=list(rig),score=scores(records,ix),
                  profiles={p:scores([r for r in records if r[4]==p],ix) for p in PROFILES})
        if len(rig)==2:
            item['compared']=[marginal(records,RIGS.index((k,)),ix) for k in rig]
            for q in item['compared']:
                v=values[q['first']]['score']
                ensure(item['score']['matched']==v['matched']+q['won']-q['lost'] and
                       item['score']['extra']==v['extra']+q['added']-q['avoided'],'incremental effects')
        values.append(item)
    estimates=[folds(records,n,k) for k in (1,2)] if n>1 else []
    cases=[r for r in records if r[6]!=r[8]]
    return dict(seeds=n,sessions=proof,locations=list(ALL),rigs=values,selected=estimates,centre=CENTRE,
        extremes=EXTREMES,trials=len(records),changes=len(cases),reference_valid=sum(r[7] for r in records),
        offers=sum(r[6]==2 for r in cases),releases=sum(r[6]!=2 for r in cases),
        independent_checks=(len(RIGS)-1)*len(records),data=sha256(coded).hexdigest(),
        source=fingerprint(Path(__file__)),policy=fingerprint(HERE/'ballots.py'),
        design=fingerprint(HERE/'subsets.md'),matrix=fingerprint(PLAN)),coded


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--until',type=int,choices=range(1,6),default=5)
    p.add_argument('--write',action='store_true')
    a=p.parse_args()
    q,csvs=summary(a.until)
    ensure(a.until==5 or not a.write,'only all five blocks can be published')
    print(q['trials'],'open decisions,',q['offers'],'loan and',q['releases'],'return calls')
    for idx in (CENTRE,EXTREMES,-1):
        v=q['rigs'][idx];print(v['sites'],v['score'])
    for f in q['selected']:print('Leave one seed out',f['count'],[NAMES[j] for j in f['selected']],f['score'])
    if a.until<5:return
    r=read(OUT/'results.json')
    ensure(q['matrix']==r['matrix'],'experiment provenance')
    for name,record in q['sessions'].items():
        ensure(all(r['sessions'][name][k]==h for k,h in record.items()),'different run')
    if a.write:
        if not TARGETS.exists():
            with TARGETS.open('xb') as f:f.write(csvs)
        if not REPORT.exists():
            with REPORT.open('x',encoding='utf8',newline='\n') as f:
                json.dump(q,f,allow_nan=False,indent=2,sort_keys=True);f.write('\n')
    ensure(read(REPORT)==q and TARGETS.read_bytes()==csvs,'archived subset results')


if __name__=='__main__':main()
