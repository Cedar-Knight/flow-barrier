"""Post-transfer investigation. Run independently of the frozen map comparison."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import argparse
import os
import sys
import json
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
CONTROL=HERE.parent/'control'
INPUTS=HERE.parent/'inputs'
BIN=ROOT/'build/regional/control'
sys.path.insert(0,str(CONTROL))
from bench import fingerprint,GUARD
from audit import CITIES,run_one
from scenarios import build,NAMES
from records import digest,check,rows,to_json,write_csv
import messages

PILOT=tuple(range(3101,3105))
REPEAT=tuple(range(8101,8113))
SETTINGS={'source':(0,1),'exit':(0,-1),'reserve':(.18,0),'early':(.13,0),
          'source18':(.18,1),'exit18':(.18,-1)}
REFERENCE=('fixed','topo2','topo3','dense')
OPTIONS=('topo2','topo3')


def invoke(*args):
    p=subprocess.run([str(a) for a in args],cwd=ROOT,creationflags=subprocess.CREATE_NO_WINDOW,
                     stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
    if p.returncode:raise RuntimeError(p.stdout)
    if 'Completed ' in p.stdout:print(p.stdout.strip().splitlines()[-1],flush=True)


def compile_variant(dest,setting):
    dest.mkdir(parents=True)
    rate,span=SETTINGS[setting]
    cfg=dest/'Setting.cs'
    cfg.write_text('namespace TidalDecision { internal static class GuardSetting { '+
                   f'internal const double Rate={rate}; internal const int Span={span};'+' } }\n',encoding='ascii')
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    csc=[compiler,'/nologo','/noconfig','/codepage:65001','/warnaserror+','/optimize+',
         '/reference:System.dll','/reference:System.Core.dll']
    # A C# alias replaces the estimator entry point. The simulated roads,
    # evaluator, replay protocol and immutable pair controller remain identical.
    for p in [CONTROL/'sim/Observe.cs',CONTROL/'Bridge.cs']:
        data=p.read_text(encoding='utf8')
        check(data.count('using TidalDecision;')==1,'Unexpected observer interface')
        (dest/p.name).write_text('using PairController=TidalDecision.GuardedPair;\n'+data,
                                encoding='utf8',newline='\n')
    dll=dest/'TidalDecision.dll'
    invoke(*csc,'/target:library',f'/out:{dll}',CONTROL/'Policy.cs',HERE/'Guard.cs',cfg)
    csc.extend(['/target:exe',f'/reference:{dll}'])
    invoke(*csc,f'/out:{dest/"Messages.exe"}',dest/'Bridge.cs')
    src=[p for p in sorted((CONTROL/'sim').glob('*.cs')) if p.name!='Observe.cs']
    invoke(*csc,f'/out:{dest/"Region.exe"}',*src,dest/'Observe.cs')
    invoke(dest/'Region.exe','self-test',INPUTS/'fix')


def audit(job):
    binary,data=job
    messages.EXE=binary/'Messages.exe'
    return run_one(data)


def perform(root,settings,seeds,workers,verify,table):
    check(fingerprint()==json.loads(GUARD.read_text(encoding='ascii')),'Original protocol changed')
    cases=root/'cases'
    if not verify:
        root.mkdir(parents=True)
        build(INPUTS,cases,CITIES,seeds)
    with tempfile.TemporaryDirectory() as temp:
        cp=Path(temp)/'replica'
        build(INPUTS,cp,CITIES,seeds)
        for m in CITIES:
            check(digest(cases/m/'cases.csv')==digest(cp/m/'cases.csv'),'Altered generation')
    names=[f'{s}-{k}' for s in NAMES for k in seeds]
    tasks=[]
    for mode in ('original',*settings):
        binary=BIN if mode=='original' else root/'bin'/mode
        rules=REFERENCE if mode=='original' else OPTIONS
        out=root/mode
        if not verify:
            if mode!='original':compile_variant(binary,mode)
            print(mode,flush=True)
            for m in CITIES:
                invoke(binary/'Region.exe',INPUTS/m,cases/m,out/m,','.join(rules),workers,12,'*')
        for m in CITIES:tasks.append((binary,(m,INPUTS,cases,out,rules,names,12)))
    summary={}
    with ProcessPoolExecutor(max_workers=min(4,workers)) as pool:
        for job,res in zip(tasks,pool.map(audit,tasks)):
            summary.setdefault(job[1][3].name,[]).append(res)
    to_json(table/'audit.json',summary)
    analyse(root,settings,table)


def analyse(root,settings,table):
    data=[]
    for m in CITIES:
        base={r['case']:r for r in rows(root/'original'/m/'runs.csv') if r['policy']=='fixed'}
        cases={r['case']:r for r in rows(root/'cases'/m/'cases.csv')}
        for mode in ('original',*settings):
            for r in rows(root/mode/m/'runs.csv'):
                key=r['case'];b=base[key];c=cases[key]
                check(r['trips']==r['completed']==b['trips'] and r['demand_sha']==b['demand_sha'],'Unpaired')
                cost=lambda x:int(x['waiting'])+int(x['driving'])
                donor='R' if c['plan']=='1' else 'A'
                def portion(x,cat,field):return int(x[cat+'_'+field])
                def tail(cat):return round(100*(portion(r,cat,'p95')/portion(b,cat,'p95')-1),6)
                data.append([m,key,c['seed'],c['scenario'],mode,r['policy'],r['trips'],cost(b),cost(r),
                             portion(b,donor,'total'),portion(r,donor,'total'),portion(b,donor,'p95'),
                             portion(r,donor,'p95'),tail(donor),tail('C'),r['changes'],r['aborts'],
                             r['borrowed'],r['remaining'],r['waiting'],r['trip_sha']])
    cols='map case seed scene mode sites n baseline_s actual_s donor0_s donor_s donor_p95_0 donor_p95 donor_pct side_pct changes aborts borrowed remaining waiting ledger_sha'
    write_csv(table/'paired.csv',cols,data)
    from score import totals
    totals(table)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--workers',type=int,default=6)
    ap.add_argument('--verify',action='store_true')
    ap.add_argument('--table',type=Path)
    ap.add_argument('--confirm',action='store_true')
    args=ap.parse_args()
    folder=args.root.resolve()
    selected=('reserve','early')
    if args.confirm:
        protocol=json.loads((HERE/'selection.json').read_text(encoding='ascii'))
        check(protocol['settings']=={k:list(SETTINGS[k]) for k in selected} and
              protocol['seeds']==list(REPEAT) and not set(REPEAT).intersection(PILOT),'Incorrect protection plan')
        for key,h in protocol['files'].items():check(digest(ROOT/key)==h,'Changed plan '+key)
    perform(folder,selected if args.confirm else tuple(SETTINGS),REPEAT if args.confirm else PILOT,
            args.workers,args.verify,args.table or folder/'scores')
