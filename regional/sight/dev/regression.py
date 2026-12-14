"""Dry-run the two acquisition paths on archived pilot sessions, including negative tests.

No city launches, no model training and no modifications to the originals.
Use disposable copies of the audit tables. Raw videos are unnecessary here.
"""
from __future__ import annotations
from copy import deepcopy
import csv
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import run_matrix as m
import design
import replicate
from verify import rows,check,sha


def stage(name,dest):
    source=design.WORK/name
    for p in source.rglob('*'):
        if not p.is_file() or p.suffix.lower() not in ('.csv','.txt','.json','.log','.py','.onnx'):continue
        key=p.relative_to(source)
        if key.parts[0] in {'shutter','provenance.json'}:continue
        target=dest/name/key
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(p,target)
    check((dest/name/'verified.json').is_file(),'need a verified pilot')
    shutil.copyfile(design.WORK/'Trace.exe',dest/'Trace.exe')
    shutil.copyfile(design.WORK/'Schedule.exe',dest/'Schedule.exe')


def mutate(csvfile,index,name,value,call):
    data=list(rows(csvfile))
    original=csvfile.read_bytes()
    data[index][name]=value
    try:
        with csvfile.open('w',newline='',encoding='utf8') as f:
            w=csv.DictWriter(f,list(data[0]));w.writeheader();w.writerows(data)
        try:call()
        except ValueError as e:
            return str(e)
        raise AssertionError('accepted corrupted evidence '+name)
    finally:csvfile.write_bytes(original)


def preview(name):
    state=design.create()
    with TemporaryDirectory(dir=design.WORK,prefix='check-') as folder:
        work=Path(folder);h=work/name
        stage(name,work)
        spec=[r.split(',') for r in (h/'lineup.txt').read_text(encoding='ascii').splitlines()]
        slot,rig=map(int,(h/'rig.txt').read_text().splitlines())
        job=dict(name=name,design='counters' if (h/'physical-counters.txt').exists() else 'dense',slot=slot,rig=rig,
                 save_rgb=(h/'sensor-audit.txt').exists(),seed=int((h/'seed.txt').read_text().strip()),
                 cases=[dict(profile=p,size=int(n)) for p,n in spec])
        orig=m.WORK,m.LOCK
        try:
            # Use only a private preview stamp. It is discarded and cannot be
            # confused with the registered seed matrix.
            m.WORK=work;m.LOCK=work/'preview.json'
            m.LOCK.write_text(json.dumps(dict(preview=True,job=job),indent=2),encoding='ascii')
            result=m.examine(job,state)
        finally:m.WORK,m.LOCK=orig
        for r in result:
            home=h/('run-%02d-'%r['number']+r['profile'])
            stats=replicate.check_pair(home,r['profile'])
            check(stats['tape']==r['tape'] and stats['before']==r['base_frames'] and stats['after']==r['active_frames'],
                  'different reconstruction')
        first=h/'run-01-Morning'
        verify=lambda:replicate.check_pair(first,'Morning')
        move=next(rows(first/'changes.csv'))
        bad={}
        for tag,file,idx,key,val in [
            ('trip','trips',0,'request','100000'),('summary','result',1,'trips','333'),
            ('queue','result',0,'peak_waiting','0'),('direction','trips',1,'dx_cm','1'),
            ('segment','changes',0,'seg2','0'),('motion','motion',6,'max_error','1'),
            ('closure','interlock',int(move['empty'])-int(move['closed']),'registered','1'),
            ('fresh vote','decisions',int(move['closed'])//128,'target','2')]:
            bad[tag]=mutate(first/(file+'.csv'),idx,key,val,verify)
        print(name,'independent checks',len(result),'rejected',bad,flush=True)


if __name__=='__main__':
    for n in sys.argv[1:] or ('eye03','loops01'):preview(n)
