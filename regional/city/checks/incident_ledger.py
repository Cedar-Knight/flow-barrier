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


def verify(base):
    verify_incident(base/'street/railF3')


if __name__=='__main__':verify(Path(__file__).resolve().parents[1]/'evidence')
