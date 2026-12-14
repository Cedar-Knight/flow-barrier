"""Audit the second half using only the sealed packets and independent local game data."""
from __future__ import annotations
from pathlib import Path
import argparse
from collections import defaultdict,Counter
from statistics import mean
from bisect import bisect_right
import csv
import gzip
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from observe import E,HERE,REG,WORK,PLACES,width,read,digest,encode,put,records,ensure
from judge import policy,table,FIELDS,single
from recheck import confirm_pair
from site_check import independent

METHODS=('orig','memory','mapped')
CANDIDATES=('high','low','selected')


def truth(root,key,clock):
    # The two positions also get independent engine reference reconstructions.
    folder=root/'corpus/score'/key
    path=folder/'bodies.csv.gz'
    ensure(digest(path)==read(folder/'summary.json')['files'][path.name],'body hash')
    frames=[{} for _ in range(256)]
    with gzip.open(path,'rt',encoding='utf-8-sig',newline='') as stream:
        for row in csv.DictReader(stream):
            frame=int(row['frame'])
            if frame<256 or row['role']!='0':continue
            x,y,z,h=[float(row[k]) for k in ('x','y','z','fz')]
            if abs(x)>8.75 or abs(y)>=3 or abs(h)<=.75:continue
            k=int(row['track'])
            cell=frames[frame-256]
            ensure(k not in cell,'duplicate identity')
            cell[k]=(z,1 if h>0 else -1)
    last={}
    entered=set()
    out=[]
    for i,now in enumerate(frames):
        events=[[0.,0.,0.,0.,0.,0.] for _ in (1,-1)]
        next_entered=set()
        for vehicle,(z,sign) in now.items():
            t=events[int(sign<0)]
            live=vehicle in last and last[vehicle][1]==sign
            if live:
                a=last[vehicle][0]*sign
                b=z*sign
                near,far=(20,30) if sign==1 else (-30,-20)
                seen=vehicle in entered
                if a<near<=b:
                    t[1]+=1
                    seen=True
                if a<far<=b:
                    t[2]+=1
                    t[0]+=int(seen)
                    seen=False
                if seen:next_entered.add(vehicle)
            if 14<=z<40:
                t[3]+=1
                if live:
                    speed=abs(b-a)/(clock[i]-clock[i-1])
                    t[4]+=int(speed<.1)
                    t[5]+=min(1.,speed/.55)
        out.append(events)
        entered=next_entered
        last=now
    return out


def evaluate(root,key,feed,limit,binary):
    mount=records(root/'corpus/camera'/key/'mount.csv')
    clock=[float(r['time'])-float(mount[256]['time']) for r in mount[256:]]
    ensure(len(clock)==256 and all(b>a for a,b in zip(clock,clock[1:])) and clock[0]==0,'clock')
    ensure([int(r['frame']) for r in feed]==list(range(256,512)) and all(float(r['width'])==limit for r in feed),'split')
    ensure([float(r['time']) for r in feed]==clock,'unequal clocks')
    inputs={name:[] for name in METHODS}
    for r in feed:
        for field in METHODS:
            inputs[field].append(tuple(single(r[field+'_'+k]) for k in FIELDS[:-1])+(0.,))
        a,b=[inputs[k][-1] for k in ('orig','memory')]
        ensure(a[:6]==b[:6] and a[10:13]==b[10:13] and abs(a[6]+a[13]-b[6]-b[13])<.0001,'volume changed')
    polls=[(t,bisect_right(clock,t)-1) for t in range(128,int(clock[-1])+1,128)]
    calls=[dict(clip=key,frame=j+256,poll=t,at=clock[j]) for t,j in polls]
    def vote(label,measure):
        series=[(t,clock[j],item) for (t,j),item in zip(polls,measure,strict=True)]
        for row,result,packet in zip(calls,policy.votes(series,binary),measure,strict=True):
            ok,direction,_=result
            ensure(row.setdefault('usable',ok)==ok,'availability')
            row[label]=direction
            row[label+'_f'],row[label+'_b']=packet[6],packet[13]
    for label in METHODS:vote(label,[inputs[label][j] for _,j in polls])
    # Finish all optical decisions before reading the scoring side.
    game=truth(root,key,clock)
    actual=[policy.window(clock,game,j) for _,j in polls]
    for (_,j),row in zip(polls,actual,strict=True):
        ensure(all(abs(v-w)<.0001 for label in METHODS for v,w in zip(inputs[label][j][:3],row[:3])),'interval')
    vote('ref',actual)
    return calls,game


def calculate(rows,k,baseline):
    confusion=Counter()
    for r in rows:
        t,a=r['ref'],r[k]
        confusion['correct' if t==a!=2 else 'quiet' if t==a else 'extra' if t==2 else 'missed' if a==2 else 'wrong']+=1
    result={name:confusion[name] for name in ('correct','missed','wrong','extra','quiet')}
    result.update(active=sum(r['ref']!=2 for r in rows),usable=sum(r['usable'] for r in rows),
                  polls=len(rows),agree=result['correct']+result['quiet'],
                  mae=mean(abs(r[k+suffix]-r['ref'+suffix]) for r in rows for suffix in ('_f','_b')))
    ensure(result['active']==result['correct']+result['wrong']+result['missed'],'accounting')
    result['lost']=sum(b['orig']==b['ref']!=r[k] for r,b in zip(rows,baseline,strict=True))
    result['gained']=sum(b['orig']!=b['ref']==r[k] for r,b in zip(rows,baseline,strict=True))
    ensure(result['agree']==sum(b['orig']==b['ref'] for b in baseline)+result['gained']-result['lost'],'agreement')
    return result


def replay(compiled):
    streams=defaultdict(list)
    for p in records(E/'feed.csv'):streams[p['clip']].append(p)
    choices=read(E/'placement.json')
    groups={}
    ledger=[]
    selection={}
    for area,(batch,_) in PLACES.items():
        root=WORK/area/batch
        plan=read(REG/area/'layout.json')
        proof=read(root/'corpus/audit'/(batch+'.json'))
        ensure(proof['layout']==digest(REG/area/'layout.json'),'placement')
        for site in plan['pairs']:
            name=site['id']
            high=site['high']
            sel=choices[area][high]
            choice=independent(sel['trace'],records(root/'corpus/camera'/high/'mount.csv'))
            ensure(choice==sel['rule'],'choice mismatch')
            selection[name]=choice
            confirm_pair(root/'corpus',site,proof['snapshot'][name])
            calls={}
            check=[]
            for p in ('high','low'):
                key=site[p]
                data,game=evaluate(root,key,streams.pop(key),width(area,site),compiled)
                calls[p]=data
                check.append(game)
                for row in data:
                    row['site']=name
                    row['selected']=int(p==choice['placement'])
                ledger+=data
            ensure(check[0]==check[1],'game state disagreement')
            for r,s in zip(calls['high'],calls['low'],strict=True):
                ensure(all(r[k]==s[k] for k in ('frame','poll','at','usable','ref','ref_f','ref_b')),'comparison')
            calls['selected']=calls[choice['placement']]
            groups[name]=calls
    ensure(not streams and len(groups)==9,'site count')
    stats={}
    for group,ids in [(k,[k]) for k in groups]+[('bridges',['spanA','spanB']),
             ('Tornado',['new1','new2','new3']),('Alpine',['hill1','hill2','hill3'])]:
        streams_by_choice={p:[r for k in ids for r in groups[k][p]] for p in CANDIDATES}
        stats[group]={p:{m:calculate(x,m,streams_by_choice['high']) for m in METHODS} for p,x in streams_by_choice.items()}
    sources=[HERE/'plan.md',E/'feed.csv',E/'placement.json',REG/'sight/src/OpticalPolicy.cs',REG/'sight/matrix.json',
             REG/'sight/direction.py',REG/'sight/shadow_check.py',HERE/'observe.py',HERE/'assess.py']
    return dict(evaluations=len(ledger)*4,selection=selection,results=stats,
                files={f.relative_to(REG).as_posix():digest(f) for f in sources}),table(ledger)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    a=parser.parse_args()
    output,rows=replay(WORK/'sight/Trace.exe' if a.write else None)
    ledger=E/'polls.csv'
    if a.write:put(ledger,rows)
    ensure(ledger.read_bytes()==rows.encode('ascii'),'changed results')
    output['ledger']=digest(ledger)
    report=E/'comparison.json'
    if a.write:put(report,encode(output))
    ensure(read(report)==output,'comparison changed')
    print(len(rows.splitlines())-1,'independent view polls',output['evaluations'],'policy evaluations')
    for area in ('bridges','side','Tornado','Alpine'):
        for mount,d in output['results'][area].items():
            v=d['orig']
            print(area,mount,v['polls'],v['active'],[(x['correct'],x['missed'],x['wrong'],x['extra'],round(x['mae'],4)) for x in d.values()])
