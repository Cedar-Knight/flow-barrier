"""Replay frozen development or transfer cases with identical policy inputs."""
from pathlib import Path
import argparse
import json
import os
import subprocess

from audit import POLICIES,check_all,CITIES
from corridor import HERE
from records import check,digest,to_json
from scenarios import build,NAMES,HOLD,DEV
from summarize import summarize

ROOT=HERE.parent
GUARD=HERE/'control'/'frozen.json'


def fingerprint():
    files=[HERE/'control'/k for k in ('Policy.cs','Build.ps1','Bridge.cs','messages.py','corridor.py',
           'prepare.py','scenarios.py','sumo_bridge.py','pipeline.py','native.py','placement.py')]
    files+=list((HERE/'control/sim').glob('*.cs'))
    files+=list((HERE/'inputs').glob('*/*'))
    files+=list((ROOT/'study/model/network').glob('region.*.xml'))
    files+=[ROOT/'study/model/region.py',ROOT/'docs/evidence/sumo-pilot/pilot.py']
    return dict(files={p.relative_to(ROOT).as_posix():digest(p) for p in sorted(files)},
                transfer_seconds=12,period_seconds=15,development=list(DEV),test=list(HOLD),
                events=list(NAMES),policies=list(POLICIES),primary='topo2',secondary='topo3',
                transfer_maps=list(CITIES[1:]),micro_policy='exit',sumo_development=[311,312],
                sumo_test=list(range(2711,2723)))


def call(args):
    print(' '.join(map(str,args)),flush=True)
    subprocess.run([str(a) for a in args],cwd=ROOT,check=True,
                   creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('out',type=Path)
    ap.add_argument('--holdout',action='store_true')
    ap.add_argument('--workers',type=int,default=7)
    ap.add_argument('--sumo-python',type=Path,help='Interpreter with libsumo and netconvert on PATH')
    ap.add_argument('--audit-only',action='store_true')
    args=ap.parse_args()
    check(fingerprint()==json.loads(GUARD.read_text(encoding='ascii')),'Check protocol hash mismatch')
    out=args.out.resolve()
    dev=not args.holdout
    cities=('fix',) if dev else CITIES
    exe=ROOT/'build/regional/control/Region.exe'
    inputs=HERE/'inputs'
    schedule=out/'cases';replay=out/'replay';results=out/'tables'
    micro=out/'sumo' if args.sumo_python else None
    if not args.audit_only:
        out.mkdir(parents=True,exist_ok=False)
        build(inputs,schedule,cities,DEV if dev else HOLD)
        call([exe,'self-test',inputs/'fix'])
        for city in cities:
            call([exe,inputs/city,schedule/city,replay/city,','.join(POLICIES),args.workers,12,'*'])
    summaries=check_all(replay,schedule,dev,min(4,args.workers))
    to_json(results/'audit.json',summaries)
    if micro:
        alternate=args.sumo_python.resolve()
        mode=[] if dev else ['--holdout']
        if not args.audit_only:
            call([alternate,'-B','regional/control/sumo_bridge.py',micro,'--workers',min(6,args.workers),*mode])
        call([alternate,'-B','regional/control/micro_check.py',micro,'--out',results/'micro.json',*mode])
    summarize(replay,schedule,micro,results,dev)


if __name__=='__main__':main()
