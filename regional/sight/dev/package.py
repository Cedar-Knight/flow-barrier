"""Assemble the standalone Windows distribution from the sealed development choice.

No label readers, scene files, game libraries, GPU frameworks or downloaded
detectors go into the portable runtime. Test builds must never be packaged.
"""
import argparse
import csv
import json
from pathlib import Path
import shutil
import sys
import zipfile

HERE=Path(__file__).resolve().parent.parent
ROOT=HERE.parents[1]
VISION=HERE.parent/'vision'
WORK=ROOT/'build/regional/sight'
sys.path.insert(0,str(VISION))
from freeze import verify_locked,LOCK
from records import check,digest,to_json
from runtime import MODULES,DIST,OV_SHA


def inventory(base):
    meta=json.loads((base/'components.json').read_text(encoding='utf8'))
    check(meta['runtime']==DIST and meta['openvino']['sha256']==OV_SHA,'different runtime')
    table=base/'inventory.csv'
    with table.open(encoding='utf8',newline='') as stream:
        entries={r['file']:r for r in csv.DictReader(stream)}
    contents={p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file() and p!=table}
    check(contents==set(entries),'portable inventory differs')
    for rel,r in entries.items():
        p=base/rel
        check(p.stat().st_size==int(r['bytes']) and digest(p)==r['sha256'],'changed runtime file '+rel)
        check(p.suffix.lower() not in ('.onnx','.pt','.raw','.pth','.pdb'),'unexpected model or local data')
    return len(entries)


def stage(folder):
    state=verify_locked()
    name=state['choice']
    spec=state['candidates'][name]
    rt=WORK/'optic5'
    n=inventory(rt)
    dll=WORK/'Release/TidalSight.dll'
    # Avoid a regression in the release compilation switch.
    content=dll.read_bytes()
    for marker in (b'ExposureCheck',b'CheckPlayback',b'RecordGame',b'FixedCounters',b'OracleCounters'):
        check(marker not in content,'test instrumentation in release')
    for marker in (b'OpticalPipe',b'Viewfinder',b'OpticalPolicy',b'MedianView'):
        check(marker in content,'missing optical implementation')
    entries={'TidalSight.dll':dll,'engine/python.exe':rt/'python.exe',
             'engine/python313._pth':rt/'python313._pth','engine/inventory.csv':rt/'inventory.csv',
             'camera/lens.onnx':ROOT/'build/regional/vision/models'/name/'lens.onnx'}
    for mod in MODULES:
        f=mod+'.py'
        check(digest(VISION/f)==state['source'][f],'source changed '+f)
        entries['camera/'+f]=VISION/f
    check(digest(entries['camera/lens.onnx'])==spec['weights'],'changed optical weights')
    files={key:digest(path) for key,path in entries.items()}
    profile=dict(format='TidalSight.v3',model=name,selection=digest(LOCK),high=spec['settings']['high'],
                 low=spec['settings']['low'],threads=state['threads'],files=files,
                 device='auto' if state['deployment']=='npu' else 'cpu')
    if not folder.exists():
        (folder/'camera').mkdir(parents=True)
        shutil.copytree(rt,folder/'engine')
        for key,path in entries.items():
            if key.startswith('engine/'):continue
            shutil.copy2(path,folder/key)
        to_json(folder/'profile.json',profile)
    check(json.loads((folder/'profile.json').read_text(encoding='utf8'))==profile,'use a fresh stage')
    check(inventory(folder/'engine')==n,'runtime changed')
    for key,h in files.items():check(digest(folder/key)==h,'invalid asset '+key)
    check({k.name for k in folder.iterdir()}=={'camera','engine','profile.json','TidalSight.dll'},'unexpected files')
    check({k.name for k in (folder/'camera').iterdir()}=={'lens.onnx'}|{f+'.py' for f in MODULES},'unexpected module')
    print('Staged',n,'runtime files, controller',name,files['TidalSight.dll'],flush=True)


def export(folder,archive,saved):
    if saved.exists() or archive.exists():raise FileExistsError('Use new destinations')
    files={p.relative_to(folder).as_posix():p for p in folder.rglob('*') if p.is_file()}
    for f in ('Launch.ps1','Install.ps1','Start.cmd','Uninstall.cmd','使用说明.md','CREDITS.md'):
        files[f]=HERE/f
    check(all(len(str(saved/rel))<256 for rel in files),'Use a shorter path')
    check(not any(Path(rel).name in ('Assembly-CSharp.dll','UnityEngine.dll','ICities.dll') for rel in files),'game file')
    hashes={k:digest(p) for k,p in sorted(files.items())}
    manifest=''.join(v+'  '+k+'\n' for k,v in hashes.items()).encode('utf8')
    archive.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for rel in hashes:z.write(files[rel],rel)
        z.writestr('SHA256.txt',manifest)
    with zipfile.ZipFile(archive) as z:
        check(len(z.infolist())==len(files)+1 and set(z.namelist())==set(files)|{'SHA256.txt'},'archive file list')
        saved.mkdir(parents=True)
        z.extractall(saved)
    check((saved/'SHA256.txt').read_bytes()==manifest,'unpacked manifest')
    for key,value in hashes.items():check(digest(saved/key)==value,'unpacking '+key)
    print('Verified',len(hashes)+1,'files',archive.stat().st_size,'bytes')
    print('SHA256',digest(archive),archive)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--stage',type=Path,default=WORK/'sealed')
    p.add_argument('--archive',type=Path,default=ROOT/'output/Tidal-Vision.zip')
    p.add_argument('--saved',type=Path,default=WORK/'unpacked')
    p.add_argument('--stage-only',action='store_true')
    args=p.parse_args()
    stage(args.stage)
    if not args.stage_only:export(args.stage,args.archive,args.saved)
