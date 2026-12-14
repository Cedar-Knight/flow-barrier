"""Run only the locked paired experiment in fresh, disposable sessions.

No UI clicks. The game must be closed. Resume after an interruption only
at a complete session boundary. Keep all sessions, including null effects.
"""
from __future__ import annotations
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from design import HERE,WORK,ROOT,read,LOCK,MONO
from verify import sha,rows,audit,check
from regional.graph.diagnostics import inspect_log
from shutter import score
from records import to_json


def once(path,record):
    if path.is_file():check(json.loads(path.read_text(encoding='utf8'))==json.loads(json.dumps(record,allow_nan=False)),'audit changed '+str(path))
    else:to_json(path,record)


def execute(job,state):
    check(not (WORK/job['name']).exists(),'refuse to overwrite')
    check(shutil.disk_usage(WORK).free>(21 if job['save_rgb'] else 5)*2**30,'insufficient space')
    program=shutil.which('pwsh')
    check(program,'PowerShell 7.4+ required')
    physical=job['design']=='counters'
    cmd=[program,'-NoLogo','-NoProfile','-File',str(HERE/'dev/Exercise.ps1'),
         '-Name',job['name'],'-Seed',str(job['seed']),'-Slot',str(job['slot']),
         '-Model','counters' if physical else state['model'],
         '-Cases',';'.join(r['profile']+','+str(r['size']) for r in job['cases'])]
    if job['rig']==5:cmd.append('-Dense')
    if not physical:
        cmd+=['-High',str(state['high']),'-Low',str(state['low']),'-Threads',str(state['threads']),
              '-Device',state['device'],'-Workers','1']
        if job['save_rgb']:cmd.append('-Audit')
    print('Begin',job['name'],'request seed',job['seed'],flush=True)
    subprocess.run(cmd,cwd=ROOT,check=True)


def timetable(seed,profile,folder):
    forecast=subprocess.check_output([str(MONO/'bin/mono.exe'),str(WORK/'Schedule.exe'),str(seed),profile],
                    encoding='utf-8-sig',timeout=20)
    expected=[tuple(map(int,k.split(','))) for k in forecast.splitlines()]
    trips=list(rows(folder/'trips.csv'))
    for arm in ('fixed','tidal'):
        batch=sorted((int(r['id']),int(r['request']),int(r['direction'])) for r in trips if r['policy']==arm)
        check(batch==[(i,t,d) for i,(t,d) in enumerate(expected)],'request jitter differs from seed')
    return len(expected)


def examine(job,state):
    home=WORK/job['name']
    log=(home/'session.log').read_text(encoding='utf-8-sig')
    expected=[r['profile']+','+str(r['size']) for r in job['cases']]
    check((home/'lineup.txt').read_text(encoding='ascii').splitlines()==expected,'lineup changed')
    check([int(z) for z in (home/'rig.txt').read_text().splitlines()]==[job['slot'],job['rig']],'rig changed')
    check(int((home/'seed.txt').read_text())==job['seed'],'seed changed')
    counter=job['design']=='counters'
    check(counter==(home/'physical-counters.txt').exists(),'controller source')
    check(all(not (home/t).exists() for t in ['exercise.txt','drop-camera.txt','fault.txt','record.txt']),'diagnostics in matrix')
    stamped={r['file']:r['sha256'].lower() for r in rows(home/'build-id.csv')}
    for f,h in stamped.items():
        if f.startswith('regional/'):check(h==state['code'][f],'code differs from plan '+f)
    if not counter:
        check((home/'device.txt').read_text().strip()==state['device'] and
              ('Optical worker device '+state['device']) in log and log.count('RGB worker ready')==1,
              'Unexpected sensor engine')
        check(int((home/'workers.txt').read_text())==1,'processor count')
        check(sha(home/'inference/lens.onnx')==state['model_sha'],'model changed')
        for p in (home/'inference').glob('*.py'):
            check(sha(p)==sha(HERE.parent/'vision'/p.name),'worker drift')
        check(stamped['build/regional/sight/optic5/inventory.csv']==state['engine_sha'],'runtime drift')
        check([float(x) for x in (home/'lens.txt').read_text().splitlines()]==
            [state['threads'],state['high'],state['low']],'tuning changed')
        check((home/'sensor-audit.txt').exists()==job['save_rgb'],'recording choice')
    else:
        check(stamped['build/regional/sight/counter-source/OpticalPolicy.cs']==
              state['code']['regional/sight/src/OpticalPolicy.cs'],'counter policy drift')
    unchanged=json.loads((home/'unchanged.json').read_text(encoding='ascii'))
    check(len(unchanged['save_metadata'])==64,'no save metadata comparison')
    for i,case in enumerate(job['cases'],1):
        profile=case['profile']
        timetable(job['seed'],profile,home/f'run-{i:02d}-{profile}')
    qc=dict(inspect_log(home))
    live=qc['before_shutdown']
    check(not (live['road_path_errors'] or live['simulation_errors'] or live['exceptions']),'review player diagnostics')
    provenance=dict(plan=sha(LOCK),build=sha(home/'build-id.csv'),session=sha(home/'session.log'),player=sha(home/'player.log'),
                    diagnostics=qc,unchanged=unchanged)
    once(home/'provenance.json',provenance)
    audit_result=audit(home,WORK/'Trace.exe')
    check(not any(r['future_rejected'] for r in audit_result['rounds']),'invalid packet passed to session')
    once(home/'verified.json',{job['name']:audit_result})
    if not counter:
        scored=home/'shutter'
        if (scored/'summary.json').exists():
            prior=json.loads((scored/'summary.json').read_text())
            for p,h in prior['source'].items():check(sha(home/p)==h,'shutter evidence changed')
            for p,h in prior['files'].items():check(sha(scored/p)==h,'shutter assessment changed')
        else:
            score(home,scored)
    print('Verified',job['name'],flush=True)
    return audit_result['rounds']


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--start',type=int,default=1)
    p.add_argument('--end',type=int,default=15)
    p.add_argument('--run',action='store_true',help='Actually launch the listed game sessions')
    p.add_argument('--resume',action='store_true',help='Audit completed sessions again instead of launching them')
    a=p.parse_args()
    plan=read()
    check(1<=a.start<=a.end<=len(plan['jobs']),'range')
    streams={}
    for j in plan['jobs'][a.start-1:a.end]:
        h=WORK/j['name']
        check(read()==plan,'updated plan during acquisition')
        if a.run and (not h.exists() or not a.resume):execute(j,plan)
        for row in examine(j,plan):
            key=row['seed'],row['profile']
            check(streams.setdefault(key,row['tape'])==row['tape'],'different traffic requests across methods')
    print('Verified %d sessions, %d unique matched traffic schedules'%(a.end-a.start+1,len(streams)),flush=True)


if __name__=='__main__':main()
