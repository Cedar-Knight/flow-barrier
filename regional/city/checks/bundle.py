"""Standalone offline package. No game, installed mods, worker or model bundled."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZIP_STORED,ZIP_DEFLATED,ZipInfo

CITY=Path(__file__).resolve().parents[1]
ROOT=CITY.parents[1]
OUTPUT=ROOT/'output'
E=CITY/'evidence'

def require(ok,reason):
    if not ok:raise ValueError(reason)

def archive_bytes(file):
    """Mirror the checkout line endings. Preserve the frozen inputs and all records."""
    data=file.read_bytes()
    if file.suffix=='.cmd':
        return data.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
    if (file.suffix in ('.md','.py','.cs') and E not in file.parents
            and file not in (CITY/'plan/followup.md',CITY/'optics/instant.py')):
        return data.replace(b'\r\n',b'\n')
    return data

def files():
    yield ROOT/'复核全城对照.cmd'
    yield CITY/'checks/recompute.py'
    yield CITY/'checks/camera_replay.py'
    yield CITY/'checks/depth_ledger.py'
    yield CITY/'checks/slow_labels.py'
    yield CITY/'checks/layout_ledger.py'
    yield CITY/'checks/network_ledger.py'
    for tag in ('fix','crew','dam','ferry','garden'):
        for csv in ('nodes.csv','segments.csv','lanes.csv','turns.csv'):
            yield CITY.parent/'data'/tag/csv
    for rel in ('vision/game/Station.cs','vision/labels.py','vision/window.py','show/src/Articulation.cs',
                'city/plan/alignment.py','city/plan/layouts.py','city/plan/modules.py'):
        yield CITY.parent/rel
    yield CITY/'checks/axis_audit.py'
    yield CITY/'checks/instant_ledger.py'
    yield CITY/'checks/film_clock.py'
    yield CITY/'checks/cycle_ledger.py'
    yield CITY/'checks/fixture_ledger.py'
    yield CITY/'checks/lamp_ledger.py'
    yield CITY/'checks/band.py'
    yield CITY/'checks/section_ledger.py'
    yield CITY/'checks/incident_ledger.py'
    yield CITY/'checks/access_ledger.py'
    yield CITY/'checks/access_summary.py'
    yield CITY/'channel/departure.md'
    yield CITY/'fixtures/README.md'
    yield CITY/'optics/instant.py'
    yield CITY/'view/direction_check.py'
    yield CITY/'view/theatre.py'
    yield CITY/'view/passage.py'
    yield CITY/'view/review.html.in'
    yield OUTPUT/'Tidal-City-Day1.html'
    yield CITY/'protocol.md'
    yield CITY/'plan/followup.md'
    yield CITY/'plan/alignment.md'
    yield CITY/'plan/layouts.md'
    yield CITY/'plan/streets.csv'
    yield CITY/'optics/plan.md'
    yield CITY/'optics/depth.md'
    for item in sorted(E.rglob('*')):
        if item.is_file():
            require(item.suffix.lower() in ('.txt','.json','.csv','.bin','.png') or item.name.endswith('.csv.gz') or item==E/'street/access.md','Unexpected evidence file '+item.name)
            yield item
    yield OUTPUT/'pdf/Tidal-City-Day1.pdf'
    for stamp in ('AA.mp4','AB.mp4','Incident.png','Corridor.png','Overview.png'):
        yield OUTPUT/('Tidal-City-'+stamp)
    for optional in ('Street','Inspection','Review','Cycle','Refusal'):
        file=OUTPUT/('Tidal-City-'+optional+'.mp4')
        require(file.is_file(),'Missing local film '+optional)
        yield file

def pack():
    manifest={}
    entries=[(file.relative_to(ROOT).as_posix(),file) for file in files()]
    entries.append(('README.md',CITY/'checks/offline.md'))
    entries.append(('regional/city/README.md',CITY/'checks/lab-archive.md'))
    with TemporaryDirectory(prefix='.tidal-archive-',dir=OUTPUT) as temp:
        scratch=Path(temp)
        archive=scratch/'Tidal-City-Day1.zip'
        with ZipFile(archive,'x') as z:
            for key,file in sorted(entries):
                require(file.resolve().is_relative_to(ROOT) and not file.is_symlink(),'External path')
                require(key not in manifest and '..' not in key.split('/') and not key.startswith('/'),'Bad member')
                data=archive_bytes(file)
                require(data,'Empty file '+key)
                manifest[key]=hashlib.sha256(data).hexdigest()
                compress=ZIP_STORED if file.suffix in ('.mp4','.png','.pdf') else ZIP_DEFLATED
                z.writestr(ZipInfo(key),data,compress_type=compress)
            z.writestr(ZipInfo('SHA256.json'),json.dumps(manifest,indent=2,ensure_ascii=False)+'\n',compress_type=ZIP_DEFLATED)
        dest=scratch/'offline'
        with ZipFile(archive) as z:
            require(z.testzip() is None and set(z.namelist())==set(manifest)|{'SHA256.json'},'Zip integrity')
            z.extractall(dest)
        saved=json.loads((dest/'SHA256.json').read_text(encoding='utf-8'))
        require(manifest==saved and all(hashlib.sha256((dest/k).read_bytes()).hexdigest()==v for k,v in saved.items()),
                'Byte mismatch')
        verify=dest/'regional/city/checks/recompute.py'
        subprocess.run([sys.executable,'-I','-B',str(verify),'--media'],cwd=dest,check=True)
        result=OUTPUT/archive.name
        archive.replace(result)
        print(result,len(manifest),'files',round(result.stat().st_size/1048576,2),'MiB')
if __name__=='__main__':pack()
