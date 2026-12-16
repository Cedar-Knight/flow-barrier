"""Replay the rejected bent divider example from compact independent excerpts."""
import csv
import json
import sys
from pathlib import Path
from itertools import groupby
from hashlib import sha256


def check(ok,message):
    if not ok:raise ValueError(message)


def read(p):return json.loads(p.read_bytes())


def table(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def verify_incident(folder):
    body=table(folder/'departure_body.csv')
    cars=table(folder/'departure_samples.csv')
    meta=read(folder/'departure_case.json')
    stats=read(folder/'rail.json')
    raw=read(folder/'audit.json')['files']
    check(meta['source']=={k:raw[k] for k in ['envelope.csv','cars.bin','pins.csv']} and
          all(stats['files'][k]==raw[k] for k in ['envelope.csv','pins.csv']),'Incident source')
    for name in ('departure_body.csv','departure_samples.csv'):
        check(sha256((folder/name).read_bytes()).hexdigest()==meta[name],'Changed incident sample')
    check([int(r['tick']) for r in body]==list(range(44030,44158)),'Missing envelope sample')
    check([int(r['t']) for r in cars]==list(range(43648,47977,8)) and
          all(r['identity']=='9698' and r['vehicle']=='15358' and r['path']=='195567' for r in cars),
          'Different run, path or lifetime')
    hits=table(folder/'rail_contacts.csv')
    by_tick={int(r['t']):r for r in cars}
    overlap=[]
    ref=meta['world_origin_m']
    matched=0
    for v in body:
        t=int(v['tick'])
        check(int(v['id'])==15358 and int(v['step'])==416,'Nonstationary interval')
        z=float(v['z'])
        dz=float(v['dz'])
        margin=abs(z-6.)-.12-dz
        check(abs(margin-float(v['gap']))<.00001 and dz>0,'Wrong projection')
        if margin<=0:overlap.append(t)
        if t in by_tick:
            r=by_tick[t]
            check(r['segment']=='5620' and r['slot']=='5' if t<44128 else
                  r['segment']=='35778' and r['slot']=='5','Unexpected assignment during excursion')
            check(max(abs(float(v[a])+ref[i]-int(r[a+'10'])/10) for i,a in enumerate('xz'))<.0502,
                  'Two position streams disagree')
            matched+=1
    check(overlap==[t for r in hits for t in range(int(r['begin']),int(r['end'])+1)]
          and len(overlap)==stats['body']['contacts']==32 and matched==16 and len(hits)==2
          and stats['body']['contact_while_advancing']==0 and not stats['verified'],'Incident length')
    phases=[(int(r['tick']),key) for key,vs in groupby(body,key=lambda b:
            -1 if float(b['z'])+float(b['dz'])<5.88 else 1 if float(b['z'])-float(b['dz'])>6.12 else 0)
            for r in [next(vs)]]
    check(phases==[(44030,1),(44046,0),(44062,-1),(44078,0),(44094,1)],'Excursion order')
    # A later turnaround on an external road also matters when counting unique users.
    b=[(r['segment'],r['slot']) for r in cars]
    trace=[pair for pair,_ in groupby(b)]
    check(trace==[('5620','5'),('35778','5'),('16012','7'),('29276','5'),('29276','4'),('16012','6'),
                  ('35778','7'),('5620','7'),('35006','7'),('2739','7')],'Loan and donor trip order')
    check(int(by_tick[45904]['x10'])<min(int(by_tick[t]['x10']) for t in (45648,46448)) and
          all(r['slot']=='5' and r['segment']=='5620' for r in cars if int(r['t'])<44128),'Turn position')
    check(any(r['phase']=='borrowed' and r['identity']=='9698' and r['linked']=='1' and
              int(r['first'])==47152 and int(r['last'])==47976 for r in table(folder/'vehicles.csv')),
          'Overlapping vehicle missing from linked count')
    print('Rail rejection',len(overlap),'ticks,',matched,'matching samples. Same vehicle entered the loan later.')


def verify_turnback(folder):
    blocked=read(folder/'cancelled_rail.json')['body']
    v=read(folder/'end_turn.json')
    audit=read(folder/'audit.json')['files']
    check(v['source']=={k:audit[k] for k in ('cars.bin','near-divider.csv','fleet.csv','life.csv')} and
          v['samples']==sha256((folder/'end_turn.csv').read_bytes()).hexdigest() and
          v['contacts']==sha256((folder/'near_contacts.csv').read_bytes()).hexdigest(),'End turn sources')
    only,=table(folder/'rail_contacts.csv')
    check((only['model'],only['identity'],only['id'])==('Police Car','4506','10377') and
          blocked['contacts']==int(only['samples'])==16 and blocked['closest_tick']==24170 and
          blocked['behaviour']['raw']==audit['near-divider.csv'] and
          int(only['advancing'])==0 and int(only['pose'])==0,'Stationary overlap episode')
    hits=table(folder/'near_contacts.csv')
    check([int(r['tick']) for r in hits]==list(range(24170,24186)) and
          all(r['step']=='0' and r['id']=='10377' and r['identity']=='4506' and r['model']=='0'
              and r['path']=='9998' and float(r['gap'])<=0 for r in hits),'Proximity readings')
    history=table(folder/'end_turn.csv')
    check([int(r['t']) for r in history]==list(range(24080,24257,8)) and
          all(r['identity']=='4506' and r['vehicle']=='10377' for r in history),
          'End turn trace')
    for r in history:
        t=int(r['t'])
        if t==24136:
            # The pending path exposes a different segment before the new route is ready.
            previous=history[6]
            check((r['waiting'],r['path'],r['segment'],r['slot'])==('1','9998','1415','7')
                  and all(r[q]==previous[q] for q in ('x10','z10','offset')),'Pending path sample')
            continue
        check(r['segment']=='2739' and r['waiting']=='0','Resolved segment')
        if t<=24128:check(r['slot']=='4' and r['path']=='5409','Prior path')
        if 24144<=t<=24200:check((r['slot'],r['path'],r['next_slot'],r['next_seg'])==('4','9998','5','2739'),
                                   'Changed route')
        if t>=24208:check(r['slot']=='5' and r['path']=='9998','Next lane')
        if t in (24176,24184):
            check(max(abs(int(r[q+'10'])/10-float(hits[t-24170][q])) for q in ('x','z'))<.0501,'Position mismatch')
    print('End turn       16 ticks at rest. Police Car, lane 4 to 5 on segment 2739.')


def verify(base):
    verify_incident(base/'street/railF3')
    verify_turnback(base/'street/railF4')


if __name__=='__main__':verify(Path(__file__).resolve().parents[1]/'evidence')
