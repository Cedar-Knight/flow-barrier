"""A balanced, paired native experiment. Preview without acquiring a single trip."""
from pathlib import Path
import argparse
import hashlib
import json
import sys
from verify import WORK,ROOT,check,sha
HERE=Path(__file__).resolve().parent
VISION=HERE.parent/'vision'
sys.path.insert(0,str(VISION))
from freeze import verify_locked,LOCK as MODEL
LOCK=HERE/'matrix.json'
MONO=Path('D:/steam/steamapps/common/Cities_Skylines/Mono')
PROFILES=['Morning','Evening','Balanced']
# These constants are names, not a seed fitted to traffic results.
SALT='Tidal | signed native trials | 5 blocks | 2026-12'
METHODS=('centre','random','ends','array','loops')
RIGS={'local':[(1,'centre'),(2,'ends')],
      'dense':[(1,'random'),(5,'array')],
      'counters':[(5,'loops')]}


def roll(*items):
    return hashlib.sha256((SALT+'|'+':'.join(map(str,items))).encode('ascii')).hexdigest()


def plan():
    slots=sorted(range(5),key=lambda n:roll('location',n))
    jobs=[]
    seeds=[]
    for idx,location in enumerate(slots,1):
        seed=10000+int(roll('requests',idx),16)%980000
        seeds.append(seed)
        for design in sorted(RIGS,key=lambda r:roll('order',idx,r)):
            rig=RIGS[design]
            name=f'field{idx:02d}'+design
            cases=[dict(profile=p,size=n,method=m) for n,m in rig for p in PROFILES]
            cases.sort(key=lambda r:roll('trial',name,r['profile'],r['size']))
            jobs.append(dict(name=name,index=idx,seed=seed,design=design,
                   slot=location if design=='dense' else 2,rig=2 if design=='local' else 5,
                   save_rgb=idx==1 and design!='counters',cases=cases))
        cohort=[(r['profile'],r['method']) for j in jobs if j['index']==idx for r in j['cases']]
        check(sorted(cohort)==sorted((p,m) for p in PROFILES for m in METHODS),'missing pair')
    check(len(set(seeds))==5 and all(k!=3917 for k in seeds),'non-pilot request seeds')
    return jobs


def tree():
    files={HERE/p for p in ('design.py','test_plan.md','Build.ps1','dev/Exercise.ps1','compose.py','counts.py',
           'dev/Trace.cs','dev/Schedule.cs','dev/ExposureCheck.cs','dev/Playback.cs','dev/counts/make.py','dev/counts/FixedCounters.cs',
           'src/OpticalPolicy.cs','dev/PolicyTests.cs','run_matrix.py','analyze.py')}
    for folder in (HERE/'src',HERE.parent/'show/src'):
        files.update(folder.glob('*.cs'))
    return {f.relative_to(ROOT).as_posix():sha(f) for f in sorted(files)}


def create():
    data=verify_locked()
    selected=data['choice']
    setup=data['candidates'][selected]
    jobs=plan()
    return dict(version=1,name='Native median camera test',camera_lock=sha(MODEL),
        model=selected,model_sha=setup['weights'],high=setup['settings']['high'],low=setup['settings']['low'],
        threads=data['threads'],device=data['deployment'],engine_sha=sha(WORK/'optic5/inventory.csv'),
        engine={name:sha(MONO/name) for name in ('bin/mono.exe','lib/mono/2.0/mscorlib.dll')},
        code=tree(),jobs=jobs,seed_source=SALT,order='Sort SHA256 per design and per trial. One permutation covers all sites.',
        reference='5 complete native counters, every 128 game ticks, one full vehicle update for speed',
        primary='Pooled peak saving relative to own 2+2 control, by method. Ratio of centre saving to loops saving.',
        uncertainty='Enumerate 3125 joint resamples of five seeds. Both directions and all methods stay together.',
        hypotheses=['One centre camera preserves 90 percent of the positive benefit from complete five-site counters.',
           'The central minimax location saves more time than the sampled location.'],
        actions='Truth-on-tape agreement is evaluated separately. It does not predict the result of an unobserved control action.')


def read():
    state=json.loads(LOCK.read_text(encoding='utf8'))
    check(state==create(),'native plan, source or calibrated image pipeline changed')
    return state


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--lock',action='store_true')
    parser.add_argument('--verify',action='store_true')
    opt=parser.parse_args()
    if opt.lock:
        check(not LOCK.exists() and not any((WORK/j['name']).exists() for j in plan()),
              'choose a new experiment for changes after acquisition')
        with LOCK.open('x',encoding='ascii',newline='\n') as f:
            json.dump(create(),f,sort_keys=True,indent=2,allow_nan=False);f.write('\n')
    entries=read()['jobs'] if opt.lock or opt.verify else plan()
    print(len(entries),'sessions',sum(len(j['cases']) for j in entries),'matched rounds')
    for j in entries:print(j['name'],j['seed'],j['slot'],' '.join(r['profile'][0]+str(r['size']) for r in j['cases']))
