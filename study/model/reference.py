"""Separate low-load reference for the 600 m SUMO count replay."""
import argparse
import csv
import datetime as dt
import hashlib
from pathlib import Path
import statistics as st
import subprocess
import tempfile

import plans
from field_replay import pilot,ROOT

SEEDS=range(701,721)
N=120
FILE=ROOT/'study/results/sparse-trips.csv'


def speeds():
    """A scale check against probe speeds. The reporting windows and links are different."""
    source=ROOT/'study/data/speeds.csv'
    obs=list(plans.read(source))
    if [(r['site'],r['speed_mph']) for r in obs]!=[('27','18.6'),('28','23.8')]:
        raise ValueError('Check the transcription of Table 2-5')
    result={}
    for r in obs:
        site=r['site']
        if (r['direction']!='inbound' or r['days']!='weekday' or r['start_hour']!='6'
                or r['end_hour']!='10' or r['first_month']!='2025-01' or r['last_month']!='2025-10'
                or r['table']!='2-5' or r['page']!='23'):
            raise ValueError('Different measurement window')
        rows=[x for x in plans.read(FILE.with_name('replay.csv')) if x['site']==site and x['hour']=='8'
              and x['policy']=='clock' and dt.date.fromisoformat(x['date']).weekday()<5]
        if len({x['date'] for x in rows})!=23 or len(rows)!=23 or any(x['clock_in']!='3' for x in rows):
            raise ValueError('Changed peak allocation')
        n=sum(int(x['n_in']) for x in rows)
        seconds=sum(int(x['n_in'])*float(x['in_s']) for x in rows)
        result[site]=dict(site=r['name'],reported_mph=float(r['speed_mph']),n=n,days=len(rows),
                          seconds=seconds/n,nominal_mph=600*n/seconds*3600/1609.344,source=r['source'])
    return result


def scheduled():
    return [(i*120,('in','out')[i%2],f'car{i}') for i in range(N)]


def run(path):
    rows=[]
    trips=scheduled()
    with tempfile.TemporaryDirectory() as folder:
        road=Path(folder)/'road.net.xml'
        route=Path(folder)/'traffic.rou.xml'
        subprocess.run(['netconvert','-n',str(pilot.HERE/'road.nod.xml'),'-e',str(pilot.HERE/'road.edg.xml'),
                        '--no-turnarounds','-o',str(road)],check=True)
        route.write_bytes(pilot.routes(trips).encode())
        for seed in SEEDS:
            result,entered,arrived=pilot.run(road,route,trips,seed,'fixed',end=N*60,
                                              controller=lambda *_:2,return_events=True)
            if result['requested']!=N or result['arrived']!=N or result['changes']!=0:
                raise ValueError('Reference run incomplete')
            for t,d,vid in trips:
                if entered[vid]!=t*pilot.STEP or not entered[vid]<arrived[vid]<entered[vid]+60:
                    raise ValueError('Reference interactions')
                rows.append((seed,vid,d,t*pilot.STEP,entered[vid],arrived[vid]))
    with path.open('x',encoding='ascii',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(('seed','trip','direction','planned','departed','arrived'))
        writer.writerows(rows)


def summary(path=FILE):
    data=list(plans.read(path))
    original=scheduled()
    if len(data)!=N*len(SEEDS):
        raise ValueError('Incomplete reference')
    times=[]
    for i,row in enumerate(data):
        t,d,vid=original[i%N]
        start,end=float(row['departed']),float(row['arrived'])
        if (int(row['seed'])!=SEEDS[i//N] or row['trip']!=vid or row['direction']!=d or
            not start==float(row['planned'])==t*pilot.STEP or not start<end<start+60 or
            not (end/pilot.STEP).is_integer()):
            raise ValueError('Reference sequence mismatch')
        times.append(end-start)
    return dict(n=len(times),seeds=len(SEEDS),mean=st.mean(times),min=min(times),max=max(times),
                input_sha256=hashlib.sha256(pilot.routes(original).encode()).hexdigest())


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',type=Path)
    args=parser.parse_args()
    if args.run:
        run(args.run)
    print(summary(args.run or FILE))
