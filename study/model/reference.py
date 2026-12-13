"""Separate low-load reference for the 600 m SUMO count replay."""
import argparse
import csv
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
