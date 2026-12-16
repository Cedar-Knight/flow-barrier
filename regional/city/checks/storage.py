"""Optional NTFS compression for completed local City Lab recordings."""
import argparse
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import stat
import subprocess
import time

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'build/regional/city'
RUNS=BASE/'runs'
PROFILES={'Base':('cars.bin',),'Camera':('cars.bin',),'View':('view.rgb',),
          'Street':('cars.bin','signals.csv','envelope.csv')}
DEPTH=('atlas.raw','checks.raw','id.raw','over.raw','rgb.raw')
MIN_SIZE=16*1024*1024


def check(ok,why):
    if not ok:raise ValueError(why)


def eligible(mode,rel):
    parts=rel.parts
    if len(parts)==1:return parts[0] in PROFILES.get(mode,())
    return (mode=='Camera' and len(parts)==2 and re.fullmatch(r'truth-[0-4]',parts[0]) is not None
            and parts[1] in DEPTH)


def local(p):
    chain=p.relative_to(ROOT).parts
    current=ROOT
    for part in chain:
        current=current/part
        if not current.exists():return False
        if current.lstat().st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT:return False
    return current.resolve()==p


def cold_files(folders):
    for d in folders:
        if not (re.fullmatch(r'[A-Za-z0-9_-]{1,40}',d.name) and d.is_dir() and local(d)):continue
        if not all(local(d/name) for name in ('lab.txt','save-check.txt','survey.log','sound.csv')):continue
        if ((d/'save-check.txt').read_text().strip()!='unchanged'
                or 'Exit dedicated survey' not in (d/'survey.log').read_text(encoding='utf8')
                or ',end,' not in (d/'sound.csv').read_text().splitlines()[-1]):continue
        mode=(d/'lab.txt').read_text().splitlines()[0]
        for f in sorted(d.rglob('*')):
            if not eligible(mode,f.relative_to(d)) or not local(f) or not f.is_file():continue
            info=f.stat()
            if info.st_size<MIN_SIZE or info.st_nlink!=1:continue
            if info.st_file_attributes&(stat.FILE_ATTRIBUTE_READONLY|stat.FILE_ATTRIBUTE_ENCRYPTED):continue
            yield f


def digest(p,mapped):
    h=hashlib.sha256()
    with p.open('rb') as stream:
        if mapped:
            with mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as mm:h.update(mm)
        else:
            for chunk in iter(lambda:stream.read(2**20),b''):h.update(chunk)
    return h.hexdigest()


def measure(p,tool):
    # Windows localizes the summary. Failing to parse it affects the space
    # estimate only. The file attribute and full digest are always checked.
    info=p.stat()
    before=digest(p,False)
    initial=bool(info.st_file_attributes&stat.FILE_ATTRIBUTE_COMPRESSED)
    args=[str(tool),'/Q']+([] if initial else ['/C'])+[str(p)]
    result=subprocess.run(args,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    after=p.stat()
    check(result.returncode==0 and after.st_file_attributes&stat.FILE_ATTRIBUTE_COMPRESSED,
          'Could not set compressed attribute for '+p.name+' '+str(result.stderr[:160]))
    check(after.st_size==info.st_size and info.st_mtime_ns==after.st_mtime_ns and digest(p,True)==before,
          'Size, timestamp or mapped readback changed for '+str(p))
    stored=None
    match=re.search(rb'([\d,]+) total bytes of data are stored in ([\d,]+) bytes',result.stdout)
    if match and int(match[1].replace(b',',b''))==after.st_size:stored=int(match[2].replace(b',',b''))
    return dict(file=p.relative_to(RUNS).as_posix(),bytes=after.st_size,stored=stored,
                already_compressed=initial,sha256=before)


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--apply',action='store_true',help='Compress eligible files in place. Default is inventory only.')
    cli.add_argument('runs',nargs='*')
    args=cli.parse_args()
    check(os.name=='nt' and local(RUNS),'Expected local Windows run directory')
    check(all(re.fullmatch(r'[A-Za-z0-9_-]{1,40}',w) for w in args.runs),'Invalid run')
    files=list(cold_files([RUNS/w for w in sorted(set(args.runs))] if args.runs else sorted(RUNS.iterdir())))
    files.sort(key=lambda p:(p.suffix!='.raw',p.suffix!='.csv',p.name!='cars.bin',p.stat().st_size))
    print(len(files),'eligible,',sum(p.stat().st_size for p in files),'bytes',flush=True)
    if not args.apply or not files:return
    tool=Path(os.environ['SystemRoot'])/'System32'/'compact.exe'
    out=BASE/('storage-'+str(time.time_ns())+'.jsonl')
    print(out,flush=True)
    size=stored=known=0
    with out.open('x',encoding='utf8') as log:
        for i,p in enumerate(files,1):
            check(local(p) and p.is_file(),'File changed')
            row=measure(p,tool)
            log.write(json.dumps(row)+'\n')
            log.flush()
            if row['stored'] is not None:
                known+=1
                size+=row['bytes']
                stored+=row['stored']
            if i%10==0 or i==len(files) or row['bytes']>2**30:
                print(i,'mapped SHA checks,',known,'storage measurements,',size-stored,'bytes saved',flush=True)


if __name__=='__main__':main()
