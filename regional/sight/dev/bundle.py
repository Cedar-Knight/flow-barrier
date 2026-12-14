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
B=ROOT/'build/regional/bridge'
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
    python -BS regional/vision/line_support.py
    python -BS regional/vision/partitions.py
    python -BS regional/sight/paired.py
    python -BS regional/sight/replay_check.py
    python -BS regional/sight/rate_check.py
    python -BS regional/sight/shadow_check.py
    python -BS regional/sight/direction_check.py
    python -BS regional/sight/test_stock.py
    python -BS regional/sight/stock_trial.py
    python -BS regional/sight/stock_check.py
    python -BS regional/sight/ballots.py
    python -BS regional/sight/fixed_check.py
    python -BS regional/sight/subsets.py
    python -BS regional/sight/road.py
    python -BS regional/sight/mast.py
    python -BS regional/sight/acceptance.py
    python -BS regional/bridge/recheck.py
    python -BS regional/sight/dev/reel.py

The first command checks SHA-256 values. Keep the files in their extracted
locations. The second reconstructs native paired outcomes, opposing P95,
clearance intervals and uncertainty from individual game trips. The third
checks the independent city scores from event and time-window tables.
The remaining commands verify the two camera sightlines, queue accounting,
the recorded stream digests, signed crossings and counterfactual decisions
on the recorded traffic. The byte-level image proof itself was run on the
local raw originals.

* Start with regional/sight/test_plan.md, matrix.json and evidence/results.json.
* Inspect build/regional/sight/field*/run-*/trips.csv and the parallel changes,
  motion, interlock, votes and decisions tables. Guards and timing remain in
  the measured outcomes. Blank values for unobserved quantities are intentional.
* Read regional/vision/protocol.md for direction, matching and visibility.
  The full tables for the locked model are under build/regional/vision/
  evaluation/units02-holdout. The original COCO comparison weights are not included.
* The two stock commands reproduce estimates from the received station
  counts, then check them against independent vehicle poses. Missing or stale
  polls are recorded explicitly. See regional/sight/stock_plan.md.
* The optional sampling experiment in regional/sight/sampling.md also has
  27 detector archives. The rate check verifies their hashes and independently
  matches the resulting events. To run the tracker itself without a game,
  use the extracted mod's engine/python.exe -I -B regional/sight/sampling.py
  from this folder. It needs no camera images or training installation.
* See regional/sight/shadow.md for 391 city polls using the 128-tick rule.
  The Python check reconstructs the reference and both sets of decisions.
  Run engine/python.exe -I -B regional/sight/shadow_camera.py with the
  mod's interpreter to recreate the image packets from cached detections.
  Use it with regional/sight/direction.py to reproduce the supplementary
  direction test. The release does not include this experimental change.
* The paired mount follow-up is described in regional/bridge/protocol.md.
  Each pair shares one traffic scene. The bridge command checks clock and
  actor alignment before comparing recovered and lost passages separately.
* The last command verifies the source frame intervals in the short edit.
  Extract Tidal-Watch.zip separately to view the four interactive pages,
  synced game recordings and reports without installing the mod.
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


def file_hash(f):
    h=hashlib.sha256()
    with f.open('rb') as stream:
        for block in iter(lambda:stream.read(1048576),b''):h.update(block)
    return h.hexdigest()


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
        for n in ('sight','vision','bridge','show/cadence','show/src'):self.scan(REG/n,types=TEXT|{'.png'})
        for f in ('demo/verify.py','regional/show/dev/film.py','regional/show/verify.py',
               'regional/graph/records.py','regional/graph/diagnostics.py','regional/report/note.py',
               'study/report/render.py','regional/report/stills.py'):self.add(ROOT/f)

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
        for name in ('verified','proof','films','unchanged','provenance','profile','retail'):
            f=p/(name+'.json')
            if f.is_file():self.add(f)
        self.scan(p,'run-*/*.csv')
        if (p/'shutter').exists():self.scan(p/'shutter')
        mirror=S/'readbacks'/p.name
        views=[f for f in ('native','baseline','trim') if (mirror/f/'metrics.json').is_file()]
        if views:
            for view in views:self.scan(mirror/view)
            self.scan(mirror/'camera','*/mount.csv')
            self.scan(mirror,'*/run.json')
            if p.name in ('field01local','field01dense'):
                locked=read(mirror/'units02/run.json')
                for stream in locked['captures']:
                    file=mirror/'units02'/(stream['key']+'.npz')
                    require(file_hash(file)==stream['output'],'prediction cache mismatch')
                    self.add(file)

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

    def mounts(self):
        # The paired re-render is a separate experiment. No response to a
        # previous failure is used to overwrite an original held-out result.
        report=read(REG/'bridge/evidence/summary.json')
        name=report['name']
        require(bool(re.fullmatch('[A-Za-z0-9_-]{1,32}',name)),'test label')
        corpus=B/name/'corpus'
        self.add(corpus/'digests.csv')
        self.add(corpus/'audit'/(name+'.json'))
        self.scan(corpus/'score',types=TEXT|{'.gz'})
        self.scan(corpus/'camera','*/mount.csv')
        self.scan(B/name/'predictions',types={'.json','.npz'})
        for filename in ('video','page','checked'):self.add(B/'media'/(filename+'.json'))
        done=read(B/'media/checked.json')
        require(done['frames']*2==report['frames'] and done['sites']==len(report['sites'])
                and done['events']==sum(v['high']['true'] for v in report['sites'].values())
                and done['offline'] and done['missing'] and not done['sync'] and not done['errors'],'paired player')
        for key,suffix in (('video','mp4'),('html','html')):
            require(done[key]==file_hash(ROOT/'output'/('Tidal-Mounts.'+suffix)),'paired viewer changed')
        require(len(list((corpus/'camera').glob('*/mount.csv')))==6 and
                len(list((B/name/'predictions').glob('*.npz')))==6,'paired feeds')
        shots=read(REG/'bridge/figures/panels.json')
        index={(r['clip'],int(r['frame'])):r['sha256'] for r in table(corpus/'digests.csv')}
        require(len(shots)==4 and len({s['key'] for s in shots})==4,'paired panels')
        for s in shots:
            require(s['frame']==256 and s['original']==index[s['key'],s['frame']] and
                    s['sha']==file_hash(REG/'bridge/figures'/s['still']),'paired exposure')

    def formal(self):
        lock=REG/'sight/matrix.json'
        results=read(REG/'sight/evidence/results.json')
        require(results['matrix']==digest(lock.read_bytes()),'matrix mismatch')
        for task in read(lock)['jobs']:
            name=task['name'];folder=S/name
            evidence=results['sessions'][name]
            require(digest((folder/'verified.json').read_bytes())==evidence['verified'],'session changed '+name)
            self.session(folder)
        for f in ['movie/movie.json','movie/player.json','viewer/results.json',
                  'comparison/page.json','comparison/checked.json','highlights/reel.json']:
            self.add(S/f)
        self.add(REG/'report/sight.py')
        kit=S/self.viewer_kit
        release=read(kit/'sealed.json')
        nav=read(kit/'navigation.json')
        require(nav['manifest']==release['manifest'] and nav['offline'] and nav['pages']==4 and not nav['errors'],
                'viewing archive browser test')
        require(file_hash(ROOT/'output/Tidal-Watch.zip')==release['sha256'],'viewing package changed')
        self.add(kit/'sealed.json')
        self.add(kit/'navigation.json')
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
    require(bool(re.fullmatch('[A-Za-z0-9_-]+',args.viewer_kit)),'invalid watch folder')
    jobs.viewer_kit=args.viewer_kit
    jobs.source();jobs.training()
    for tag in ('eye01','eye02','eye03'):jobs.session(S/tag)
    if args.partial:
        if args.with_scores:jobs.scores();jobs.repeat()
        for label in args.extra:
            require(bool(re.fullmatch('[a-zA-Z0-9_-]+',label)),'bad preview path')
            jobs.session(S/label)
        jobs.preview();return
    jobs.scores();jobs.repeat();jobs.formal();jobs.mounts()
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
    for script in ('regional/sight/dev/bundle.py --check-tree','regional/sight/replicate.py','regional/vision/crosscheck.py',
                   'regional/vision/line_support.py','regional/vision/partitions.py','regional/sight/paired.py','regional/sight/replay_check.py','regional/sight/rate_check.py','regional/sight/shadow_check.py',
                   'regional/sight/direction_check.py','regional/sight/test_stock.py','regional/sight/stock_trial.py','regional/sight/stock_check.py','regional/sight/ballots.py','regional/sight/fixed_check.py',
                   'regional/sight/subsets.py','regional/sight/road.py','regional/sight/mast.py','regional/sight/acceptance.py','regional/bridge/recheck.py',
                   'regional/sight/dev/reel.py'):
        subprocess.run([sys.executable,'-BS',*script.split()],cwd=test,check=True)
    require(not dest.exists(),'archive already exists')
    shutil.copyfile(archive,dest)
    proof=file_hash(archive)
    require(file_hash(dest)==proof,'archive copy changed')
    print(dest,proof)
    (work/'verified.json').write_text(json.dumps(dict(entries=len(log),bytes=dest.stat().st_size,
          sha256=proof,extra=args.extra),sort_keys=True,indent=2)+'\n',encoding='ascii',newline='\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--partial',action='store_true')
    p.add_argument('--with-scores',action='store_true')
    p.add_argument('--check-tree',action='store_true')
    p.add_argument('--staging',default='release-evidence')
    p.add_argument('--viewer-kit',default='viewer-kit')
    p.add_argument('--extra',nargs='*',default=[])
    a=p.parse_args()
    if a.check_tree:check_tree()
    else:
        require(bool(re.fullmatch('[a-zA-Z0-9_-]+',a.staging)),'unexpected staging path')
        build(a)
