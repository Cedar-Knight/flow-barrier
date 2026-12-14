"""Seal the evidence, never a user's city, downloaded comparison model or a game DLL.

Whitelisted data and code only. Read back every member before publishing.
Do not require the training environment for the numerical cross-checks.
"""
from __future__ import annotations
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path,PurePosixPath
import re
import shutil
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[3]
REG=ROOT/'regional'
S=ROOT/'build/regional/sight'
V=ROOT/'build/regional/vision'
DEST=ROOT/'output/Tidal-Vision-Evidence.zip'
MANIFEST='CONTENTS.sha256'
TEXT={'.py','.cs','.html','.md','.cjs','.ps1','.cmd','.csv','.txt','.json','.toml'}
DATA={'.gz','.npz','.onnx'}
MEDIA={'.png','.pdf'}
ALLOWED=TEXT|DATA|MEDIA
RESTRICTED=re.compile(rb'(?i)(?:[a-z]:[\\/]+users[\\/]+(?!public)|\\.steam[\\/]+userdata|xwechat[_]files|steam[_]login[_]secure)')
NOTE="""# Tidal Sight | Evidence

The files have the same relative paths as the project. Use a short local
directory. Python 3.10 or newer is enough for these numerical checks.

    python -BS regional/sight/dev/bundle.py --check-tree
    python -BS regional/sight/replicate.py
    python -BS regional/vision/crosscheck.py

The first command checks SHA-256 values. Keep the files in their extracted
locations. The second reconstructs native paired outcomes, opposing P95,
clearance intervals and uncertainty from individual game trips. The third
checks the independent city scores from event and time-window tables.

* Start with regional/sight/test_plan.md, matrix.json and evidence/results.json.
* Inspect build/regional/sight/field*/run-*/trips.csv and the parallel changes,
  motion, interlock, votes and decisions tables. Guards and timing remain in
  the measured outcomes. Blank values for unobserved quantities are intentional.
* Read regional/vision/protocol.md for direction, matching and visibility.
  The full tables for the locked model are under build/regional/vision/
  evaluation/units02-holdout. The original COCO comparison weights are not included.
* See regional/show/cadence/evidence/comparison.json for the non-image repeat,
  including the rejected pilot stored separately. The previous regional study
  is archived in Tidal-Regional-Evidence.zip.

This bundle supports numerical reproduction. It omits raw RGB and auxiliary
render passes, games, saves, Steam and player logs, operating-system caches
and executable dependencies. No game installation is needed for the checks
above. Pixel re-inference, fresh training and live simulation require the
separate local recordings or new acquisitions and a suitable installation.
Videos use compressed colour and must not be substituted for original RGB.
The runtime and installer are distributed separately in Tidal-Vision.zip.
"""


def require(test,msg):
    if not test:raise ValueError(msg)


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(data):return hashlib.sha256(data).hexdigest()


def link(path):return path.relative_to(ROOT).as_posix()


def table(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


class Inventory:
    def __init__(self):self.files={}

    def add(self,p):
        require(p.resolve()==p.absolute() and p.is_file() and p.suffix.lower() in ALLOWED,'invalid evidence '+str(p))
        name=link(p)
        require('..' not in PurePosixPath(name).parts and '\\' not in name and '\n' not in name,'entry path')
        require(len(name)<201,'long filename '+name)
        if p.suffix=='.onnx':
            require(name=='build/regional/vision/models/units02/lens.onnx','foreign model')
        self.files[name]=p

    def scan(self,folder,pattern='**/*',types=TEXT,required=True):
        matches=[p for p in folder.glob(pattern) if p.is_file() and p.suffix.lower() in types and
                 not any(k.startswith('.') or k=='__pycache__' for k in p.relative_to(folder).parts)]
        if required:require(matches,'no matching evidence '+str(folder)+' '+pattern)
        for f in matches:self.add(f)

    def source(self):
        for n in ('sight','vision','show/cadence','show/src'):self.scan(REG/n,types=TEXT|{'.png'})
        for f in ('demo/verify.py','regional/show/dev/film.py','regional/show/verify.py',
               'regional/graph/records.py','regional/graph/diagnostics.py','regional/report/note.py',
               'study/report/render.py'):self.add(ROOT/f)

    def training(self):
        captures=V/'corpus'
        self.scan(captures/'audit','*.json')
        self.scan(captures/'score','**/*',TEXT|{'.gz'})
        self.scan(captures/'camera','*/mount.csv')
        for name in ('first','last','held'):self.scan(V/'contrast'/name)
        for group in ('lens01','units16','units02'):self.scan(V/'models'/group,'*.json')
        self.add(V/'models/units02/lens.onnx')
        self.scan(V/'quarantine')
        self.scan(V/'joined','*/summary.json')
        for group in ('nano','lens01','units16','units02'):
            self.scan(V/'tuning'/(group+'-dev-wide'))
        require(len(list((captures/'score').glob('*/summary.json')))==40,'incomplete corpus')

    def scores(self):
        audit=read(REG/'vision/evidence/audit.json')
        require(len(audit['checks'])==13,'development and holdout required')
        for tag,proof in audit['checks'].items():
            folder=V/'evaluation'/tag
            summary=folder/'metrics.json'
            require(digest(summary.read_bytes())==proof['sha256'],'evaluation changed')
            self.scan(folder)
            cache=V/'predictions'/read(summary)['prediction']
            require(digest((cache/'run.json').read_bytes())==proof['cache'],'unexpected prediction cache')
            self.scan(cache,types={'.json','.npz'})
        self.scan(V/'held-view','*.json')

    def session(self,p):
        self.scan(p,'*.csv')
        for name in ('lens','lineup','device','workers','options','rig','seed','sensor-audit','exercise',
                     'physical-counters','fault','drop-camera','record'):
            f=p/(name+'.txt')
            if f.is_file():self.add(f)
        for name in ('verified','proof','films','unchanged','provenance'):
            f=p/(name+'.json')
            if f.is_file():self.add(f)
        self.scan(p,'run-*/*.csv')
        if (p/'shutter').exists():self.scan(p/'shutter')
        mirror=S/'readbacks'/p.name
        if (mirror/'native/metrics.json').is_file():
            self.scan(mirror/'native')
            self.scan(mirror/'camera','*/mount.csv')
            self.scan(mirror,'*/run.json')

    def repeat(self):
        for batch,job in [('cadence','factor21'),('renewed','factor211')]:
            base=ROOT/'build/regional'/batch
            self.add(base/'sources.json')
            actual=base/'build/regional/show'
            self.scan(actual/job,'run-*/*.csv')
            self.add(actual/job/'build-id.csv')
            retail='shipped211' if batch=='renewed' else 'shipped21'
            self.scan(actual/retail,'*/run-*/*.csv')
            self.scan(actual/retail,'*/build-id.csv')

    def formal(self):
        lock=REG/'sight/matrix.json'
        results=read(REG/'sight/evidence/results.json')
        require(results['matrix']==digest(lock.read_bytes()),'matrix mismatch')
        for task in read(lock)['jobs']:
            name=task['name'];folder=S/name
            evidence=results['sessions'][name]
            require(digest((folder/'verified.json').read_bytes())==evidence['verified'],'session changed '+name)
            self.session(folder)
        for f in ['movie/movie.json','movie/player.json','viewer/results.json']:
            self.add(S/f)
        self.add(REG/'report/sight.py')
        for f in ('Tidal-Regional-Results.pdf','Tidal-Vision-Results.pdf'):
            self.add(ROOT/'output/pdf'/f)

    def inspect(self,name):
        p=self.files[name]
        a=p.read_bytes()
        if p.suffix.lower() in TEXT or p.suffix=='.gz':
            b=gzip.decompress(a) if p.suffix=='.gz' else a
            require(not RESTRICTED.search(b),'unexpected local profile in '+name)
            require(not b'\0' in b,'binary file disguised as text '+name)
        return a

    def preview(self):
        n=0
        for name in sorted(self.files):n+=len(self.inspect(name))
        print('Scanned',len(self.files),'files',round(n/2**20,1),'MiB')

    def make(self,archive):
        require(not archive.exists(),'refuse to overwrite package')
        names=sorted(self.files)
        require(len({s.casefold() for s in names})==len(names),'duplicate paths')
        with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            log={}
            def emit(name,data,stored=False):
                info=zipfile.ZipInfo(name,(2026,12,15,0,0,0))
                info.create_system=3;info.external_attr=0o100644<<16
                z.writestr(info,data,compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
                log[name]=digest(data)
            emit('README.md',NOTE.encode('utf8'))
            for i,name in enumerate(names,1):
                emit(name,self.inspect(name),self.files[name].suffix in DATA|MEDIA and not name.endswith('.onnx'))
                if not i%500:print(i,'of',len(names),flush=True)
            manifest=''.join(v+'  '+k+'\n' for k,v in sorted(log.items()))
            emit(MANIFEST,manifest.encode('utf8'))
        with zipfile.ZipFile(archive) as z:
            require(len(z.infolist())==len(log),'duplicate entry')
            for k,v in log.items():require(digest(z.read(k))==v,'readback '+k)
        print('Verified',len(log),'members',archive.stat().st_size,'bytes',flush=True)
        return log


def check_tree():
    entries=(ROOT/MANIFEST).read_text(encoding='utf8').splitlines()
    for entry in entries:
        h,k=entry.split('  ',1)
        x=ROOT/k
        require(x.resolve().is_relative_to(ROOT) and x.is_file(),'file not included '+k)
        require(digest(x.read_bytes())==h,'file mismatch '+k)
    print('All',len(entries),'SHA-256 values match.')


def build(args):
    jobs=Inventory()
    jobs.source();jobs.training()
    for tag in ('eye01','eye02','eye03'):jobs.session(S/tag)
    if args.partial:
        jobs.preview();return
    jobs.scores();jobs.repeat();jobs.formal()
    for label in args.extra:
        if not re.fullmatch('[a-zA-Z0-9_-]+',label):raise ValueError(label)
        base=S/label
        if not (base/'verified.json').exists():base,=[q.parent for q in base.glob('*/verified.json')]
        require((base/'verified.json').exists(),'missing independent audit '+label)
        jobs.session(base)
    dest=DEST
    require(not dest.exists(),'use the existing archive or choose a versioned path')
    work=S/args.staging
    work.mkdir(exist_ok=False)
    archive=work/dest.name
    log=jobs.make(archive)
    test=work/'extract'
    with zipfile.ZipFile(archive) as z:z.extractall(test)
    for script in ('regional/sight/dev/bundle.py --check-tree','regional/sight/replicate.py','regional/vision/crosscheck.py'):
        subprocess.run([sys.executable,'-BS',*script.split()],cwd=test,check=True)
    require(not dest.exists(),'archive already exists')
    shutil.copyfile(archive,dest)
    def file_hash(f):
        h=hashlib.sha256()
        with f.open('rb') as stream:
            for block in iter(lambda:stream.read(1048576),b''):h.update(block)
        return h.hexdigest()
    proof=file_hash(archive)
    require(file_hash(dest)==proof,'archive copy changed')
    print(dest,proof)
    (work/'verified.json').write_text(json.dumps(dict(entries=len(log),bytes=dest.stat().st_size,
          sha256=proof,extra=args.extra),sort_keys=True,indent=2)+'\n',encoding='ascii',newline='\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--partial',action='store_true')
    p.add_argument('--check-tree',action='store_true')
    p.add_argument('--staging',default='release-evidence')
    p.add_argument('--extra',nargs='*',default=[])
    a=p.parse_args()
    if a.check_tree:check_tree()
    else:
        require(bool(re.fullmatch('[a-zA-Z0-9_-]+',a.staging)),'unexpected staging path')
        build(a)
