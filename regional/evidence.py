"""Package the non-image study, including all cases, decisions and per-trip records."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
WORK=ROOT/'build/regional'
EXT={'.csv','.json','.py','.cs','.md','.txt','.xml','.ps1','.gz','.npz','.html','.log',
     '.cjs','.cmd','.png','.jpg'}
STORE={'.gz','.npz','.png','.jpg'}


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def items():
    files=['regional/README.md','regional/design.md','regional/engine.csv','regional/evidence.py',
           'demo/verify.py','demo/README.md','启动分节护栏.cmd','study/model/field_replay.py',
           'study/model/plans.py','study/report/render.py','output/Tidal-Atlas.html','output/Tidal-Regional.html']
    files.extend(json.loads((HERE/'control/frozen.json').read_text(encoding='ascii'))['files'])
    for name in ('control','graph','results','inputs','probe','data','maps','show','protection','report'):
        for f in sorted((HERE/name).rglob('*')):
            if f.is_file() and f.suffix in EXT:
                check(f.suffix!='.log' or f.name=='session.log','no raw engine logs')
                files.append(f.relative_to(ROOT).as_posix())
    for name in sorted(set(files)):
        f=ROOT/name
        check(f.is_file() and not f.is_symlink(), name)
        yield name,f
    for pack,score in [('repeatDev','dev'),('transfer','test')]:
        recorded=WORK/pack
        audit=json.loads((recorded/'tables/audit.json').read_text(encoding='ascii'))
        check({c['map'] for c in audit}==({'fix'} if score=='dev' else {'fix','crew','garden','ferry','dam'}),
              'unverified map scope')
        for p in sorted((recorded/'tables').rglob('*')):
            if p.is_file():
                check(p.read_bytes()==(HERE/'results'/score/p.relative_to(recorded/'tables')).read_bytes(),
                      'published tables must match audited trial '+p.name)
        for part in ('cases','replay','sumo'):
            d=recorded/part
            check(d.is_dir() and any(d.iterdir()),'missing cases, telemetry or SUMO')
            for f in sorted(d.rglob('*')):
                if not f.is_file():
                    continue
                check(f.suffix in ('.csv','.gz','.xml','.txt','.json') and not f.is_symlink(),str(f))
                yield f.relative_to(ROOT).as_posix(),f


    for job,series in [('guardpilot','pilot'),('guardrepeat','confirm')]:
        src=WORK/job
        audit=json.loads((HERE/'protection'/series/'audit.json').read_text(encoding='ascii'))
        for sheet in ('audit.json','overview.csv','paired.csv'):
            check((src/'scores'/sheet).read_bytes()==(HERE/'protection'/series/sheet).read_bytes(),'extension mismatch')
        for part in ('cases',*sorted(audit)):
            for f in sorted((src/part).rglob('*')):
                if not f.is_file():
                    continue
                check(f.suffix in ('.csv','.gz','.txt') and not f.is_symlink(),str(f))
                yield f.relative_to(ROOT).as_posix(),f


def validate(path):
    with zipfile.ZipFile(path) as z:
        index=json.loads(z.read('SHA256.json'))
        check(len(z.infolist())==len(index)+1 and set(z.namelist())==set(index)|{'SHA256.json'},'index')
        for name,sha in index.items():
            check(sha256(z.read(name)).hexdigest()==sha,'corrupt member '+name)
        for directory in ('repeatDev','transfer'):
            audit=json.loads(z.read('regional/results/'+('dev' if directory=='repeatDev' else 'test')+'/audit.json'))
            for obj in audit:
                base='build/regional/'+directory+'/'
                city=obj['map']+'/'
                check(index[base+'replay/'+city+'runs.csv']==obj['results'] and
                      index[base+'replay/'+city+'changes.csv']==obj['gates'] and
                      index[base+'cases/'+city+'cases.csv']==obj['cases_sha'],'cross-reference mismatch')
                check(sum(1 for k in index if k.startswith(base+'replay/'+city) and
                          k.endswith('.bin.gz'))==obj['runs'],'missing trip stream')
        for job,series in [('guardpilot','pilot'),('guardrepeat','confirm')]:
            audit=json.loads(z.read('regional/protection/'+series+'/audit.json'))
            base='build/regional/'+job+'/'
            for key,arms in audit.items():
                for info in arms:
                    d=base+key+'/'+info['map']+'/'
                    check(index[d+'runs.csv']==info['results'] and index[d+'changes.csv']==info['gates'] and
                          index[base+'cases/'+info['map']+'/cases.csv']==info['cases_sha'],'extension hash mismatch')
                    check(sum(1 for k in index if k.startswith(d) and k.endswith('.bin.gz'))==info['runs'],
                          'missing extension trips')
        for name,sha in json.loads(z.read('regional/protection/selection.json'))['files'].items():
            check(sha==index[name], 'changed veto '+name)
        for name,sha in json.loads(z.read('regional/control/frozen.json'))['files'].items():
            check(sha==index[name], 'input hash mismatch '+name)
        print('Verified',len(index),'files, bytes',path.stat().st_size)
    h=sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(2**22),b''):
            h.update(chunk)
    print(h.hexdigest(),path)


def package(path):
    checks={}
    with zipfile.ZipFile(path,'x',allowZip64=True,compresslevel=4) as z:
        for name,src in items():
            check(name not in checks and not name.startswith('/') and '..' not in name.split('/'),'invalid member')
            payload=src.read_bytes()
            checks[name]=sha256(payload).hexdigest()
            z.writestr(name,payload,compress_type=zipfile.ZIP_STORED if src.suffix in STORE else zipfile.ZIP_DEFLATED)
        z.writestr('SHA256.json',json.dumps(checks,indent=2)+'\n',compress_type=zipfile.ZIP_DEFLATED)
    validate(path)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=ROOT/'output/Tidal-Regional-Evidence.zip')
    parser.add_argument('--verify-only',action='store_true')
    args=parser.parse_args()
    (validate if args.verify_only else package)(args.out)
