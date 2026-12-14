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
DATA={'.gz','.npz','.onnx','.bin','.log'}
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
        if p.suffix in ('.bin','.log'):
            require(name in {'build/regional/tornado01/cars.bin','build/regional/tornado01/survey.log',
                 'build/regional/alpine01/cars.bin','build/regional/alpine01/survey.log'},'unexpected survey file')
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
               'study/report/render.py','regional/report/stills.py','regional/report/sight.py'):self.add(ROOT/f)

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

    def sixth_map(self):
        final=REG/'confirm/evidence/summary.json'
        if not final.is_file():return
        self.scan(REG/'confirm',types=TEXT|{'.png'})
        self.scan(REG/'probe')
        survey=ROOT/'build/regional/tornado01'
        records={**read(REG/'confirm/layout.json')['survey'],
                 **read(REG/'confirm/evidence/selection.json')['survey']['extra']}
        for k,h in records.items():
            f=survey/k
            require(f.parent==survey and file_hash(f)==h,'different survey '+k)
            self.add(f)
        study=read(final)
        name=study['name']
        require(bool(re.fullmatch('[a-zA-Z0-9_-]{1,28}',name)),'extra camera name')
        base=ROOT/'build/regional/confirm'
        clip=base/name
        corpus=clip/'corpus'
        self.add(corpus/'digests.csv')
        self.add(corpus/'audit'/(name+'.json'))
        self.scan(corpus/'score',types=TEXT|{'.gz'})
        self.scan(corpus/'camera','*/mount.csv')
        self.scan(clip/'predictions',types={'.json','.npz'})
        self.scan(clip/'tables','*.csv')
        self.add(clip/'packet.csv')
        for d in [base/'captures'/name,ROOT/'build/regional/tornado01',
                  B/'captures'/read(REG/'bridge/evidence/summary.json')['name']]:
            if (d/'unchanged.json').is_file():self.add(d/'unchanged.json')
        for p,h in study['files'].items():
            require(p in self.files and file_hash(self.files[p])==h,'sixth map source '+p)
        require(study['images']==3072 and len(list((clip/'predictions').glob('*.npz')))==6,'sixth map coverage')

    def curb_width(self):
        for site in ('crew01','dam01'):
            self.add(ROOT/'build/regional'/site/'lanes.csv')
        evidence=REG/'curb/evidence'
        self.scan(REG/'curb',types=TEXT|{'.png'})
        self.scan(REG/'commission',types=TEXT)
        self.add(REG/'report/commission.py')
        self.add(ROOT/'output/pdf/Tidal-Camera-Check.pdf')
        self.add(ROOT/'build/regional/preserve_pairs.py')
        survey=ROOT/'build/regional/alpine01'
        records={**read(REG/'curb/layout.json')['survey'],
                 **read(evidence/'selection.json')['survey']['extra']}
        for k,h in records.items():
            path=survey/k
            require(path.parent==survey and file_hash(path)==h,'survey source '+k)
            self.add(path)
        name=read(evidence/'curb.json')['name']
        require(bool(re.fullmatch('[a-zA-Z0-9]{1,28}',name)),'seventh run')
        base=ROOT/'build/regional/curb'
        folder=base/name
        corpus=folder/'corpus'
        self.add(survey/'unchanged.json')
        self.add(base/'captures'/name/'unchanged.json')
        self.add(corpus/'digests.csv')
        self.add(corpus/'audit'/(name+'.json'))
        self.scan(corpus/'score',types=TEXT|{'.gz'})
        self.scan(corpus/'camera','*/mount.csv')
        self.scan(folder/'predictions',types={'.json','.npz'})
        for area in ('confirm','curb'):
            item=read(evidence/(area+'.json'))
            sub=ROOT/'build/regional'/area/item['name']
            require(item['images']==3072 and len(list((sub/'predictions').glob('*.npz')))==6,'road width coverage')
            pic=read(REG/'curb/figures'/(area+'.json'))
            match=[v['sha256'] for v in table(sub/'corpus/digests.csv')
                   if v['clip']==pic['clip'] and int(v['frame'])==pic['frame']]
            require(match==[pic['original']] and file_hash(REG/'curb/figures'/pic['still'])==pic['sha'],'curb exposure')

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
        if p.suffix.lower() in TEXT or p.suffix in ('.gz','.log'):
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
            note=NOTE
            if 'regional/confirm/evidence/summary.json' in names:
                note+='''

## Additional city check

Run this separately from the main study.

    python -BS regional/confirm/census.py
    python -BS regional/confirm/judge.py
    python -BS regional/bridge/exposure.py
    python -BS regional/bridge/site_check.py

These check the survey, the paired views, the two sets of slow-traffic votes
and the separate render and simulation clocks. The last script also checks the
first-half selection and second-half matched counts. With NumPy, add --geometry
to census.py for road exclusions, site positions and the vehicle lifetime audit.
The observer on this city did not change any roads. To re-track the archived
detections, the mod's interpreter can run the optical observer by itself.

    engine/python.exe -I -B regional/confirm/optical.py '''+read(REG/'confirm/evidence/summary.json')['name']+'\n'
            note+="""

## Road width and parked cars

These commands compare the mapped band with the original on identical clocks.

    python -BS regional/curb/evaluate.py confirm
    python -BS regional/curb/evaluate.py curb
    python -BS regional/curb/busy_score.py

The first city suggested the test. The second was reserved for this question.
The last command compares four alternatives on previously seen busier streets.
Use regional/curb/README.md for the separate denominators.
Recreate the pixel-only measurements with the extracted game package's
interpreter, retaining -I and -B. The following commands consume the camera
calibration and cached detector outputs. The full rule uses a separate evaluator.

    engine/python.exe -I -B regional/curb/replay.py confirm
    engine/python.exe -I -B regional/curb/replay.py curb
    engine/python.exe -I -B regional/curb/replay.py bridge
    engine/python.exe -I -B regional/curb/replay.py check-sixth
    engine/python.exe -I -B regional/curb/replay.py survey
    engine/python.exe -I -B regional/curb/geometry.py
    engine/python.exe -I -B regional/curb/busy_views.py

The survey and geometry commands also need the two archived road surveys.
They check the full site ranking and life histories apart from the observer.

## Camera placement and lane requests

This separate analysis uses only the second halves of the nine paired sites.
Read regional/commission/README.md and output/pdf/Tidal-Camera-Check.pdf.
Check the choice, reset reference and votes with the first command. The second
requires the extracted mod interpreter and reruns tracking from detections.

    python -BS regional/commission/assess.py
    engine/python.exe -I -B regional/commission/observe.py
"""
            emit('README.md',note.encode('utf8'))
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
    jobs.scores();jobs.repeat();jobs.formal();jobs.mounts();jobs.sixth_map();jobs.curb_width()
    for label in args.extra:
        if not re.fullmatch('[a-zA-Z0-9_-]+',label):raise ValueError(label)
        base=S/label
        if not (base/'verified.json').exists():base,=[q.parent for q in base.glob('*/verified.json')]
        require((base/'verified.json').exists(),'missing independent audit '+label)
        jobs.session(base)
    dest=DEST if not args.candidate else S/(args.staging+'-candidate.zip')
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
    if (test/'regional/confirm/evidence/summary.json').is_file():
        for script in ('regional/confirm/census.py','regional/confirm/judge.py','regional/bridge/exposure.py','regional/bridge/site_check.py'):
            subprocess.run([sys.executable,'-BS',script],cwd=test,check=True)
    for area in ('confirm','curb'):
        subprocess.run([sys.executable,'-BS','regional/curb/evaluate.py',area],cwd=test,check=True)
    subprocess.run([sys.executable,'-BS','regional/curb/busy_score.py'],cwd=test,check=True)
    subprocess.run([sys.executable,'-BS','regional/commission/assess.py'],cwd=test,check=True)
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
    p.add_argument('--candidate',action='store_true',help='Verify a staged release without changing the published copy')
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
