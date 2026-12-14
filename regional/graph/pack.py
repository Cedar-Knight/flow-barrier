"""Freeze raw game records without copying installation paths or player logs."""
from pathlib import Path
import sys
import gzip
import hashlib
import re

import numpy as np
from records import TABLES, read_vehicles, validate, digest, rows, to_json, check

DYNAMIC = 4096 | 8192 | 16384 | 32768 | 2097152 # transient traffic, crossing and blocked flags


def engine(d):
    s=(d/'survey.log').read_text(encoding='utf8')
    p=(d/'player.log').read_text(encoding='utf8',errors='replace')
    before,sep,after=p.partition('Waiting for simulation to quit')
    check(sep and 'Simulation terminated' in after and 'Exit dedicated survey' in s,'Session has not ended')
    check('ERROR' not in s and 'COMPLETE tick=' in s,'Incomplete observer')
    markers=['Path find error:', 'Simulation error:', 'NullReferenceException',
             'IndexOutOfRangeException','InvalidOperationException','Unknown prefab:',
             'was not found in the localization files', "Can't add component"]
    return {'game':re.search(r'Game ([^\n]+)',s).group(1),
            'before_quit':{k:before.count(k) for k in markers},
            'after_quit':{k:after.count(k) for k in markers},
            'completion':re.search(r'COMPLETE tick=([^\n]+)',s).group(1),
            'tmpe':re.search(r'Assembly TrafficManager, Version=([^,]+)',p).group(1)}


def compare(d):
    # Internal endpoint IDs and transition membership must survive the observation.
    changed={}
    for name in TABLES:
        a=list(rows(d/(name+'.csv')))
        b=list(rows(d/(name+'-end.csv')))
        if name=='turns':
            a.sort(key=lambda x: tuple(x.values()))
            b.sort(key=lambda x: tuple(x.values()))
        check(len(a)==len(b),'Network topology changed '+name)
        changes={}
        for l,r in zip(a,b):
            for k in l:
                if l[k]!=r[k]:
                    if name=='segments' and k=='flags':
                        check(not ((int(l[k])^int(r[k]))&~DYNAMIC),'Static flags changed')
                    else:
                        raise ValueError('Network changed in '+name+' '+k+' '+repr([l,r]))
                    changes[k]=changes.get(k,0)+1
        changed[name]=changes
    return changed


def pack(src,dest):
    report=engine(src)
    report['dynamic_changes']=compare(src)
    a=read_vehicles(src)
    report['vehicles']=validate(src,a)
    report['scenario']=(src/'survey.txt').read_text(encoding='ascii').splitlines()[0]
    report['binary_sha256']=digest(src/'cars.bin')
    check(not dest.exists(),'Choose a new archive folder')
    dest.mkdir(parents=True)
    for name in [*TABLES,'life','terminals','fleet','census','versions']:
        (dest/(name+'.csv')).write_bytes((src/(name+'.csv')).read_bytes().replace(b'\r\n',b'\n'))
    for name in TABLES:
        original=(src/(name+'-end.csv')).read_bytes().replace(b'\r\n',b'\n')
        if original!=(dest/(name+'.csv')).read_bytes():
            (dest/(name+'-end.csv')).write_bytes(original)
    raw=(src/'signals.csv').read_bytes().replace(b'\r\n',b'\n')
    (dest/'signals.csv.gz').write_bytes(gzip.compress(raw,compresslevel=7,mtime=0))
    np.savez_compressed(dest/'cars.npz',**{key:a[key] for key in a.dtype.names})
    restored=read_vehicles(dest)
    check(hashlib.sha256(restored).hexdigest()==report['binary_sha256'],'Column reassembly mismatch')
    report['files']={p.name:digest(p) for p in sorted(dest.iterdir())}
    to_json(dest/'manifest.json',report)
    print(dest,report['vehicles'],report['dynamic_changes'],sum(p.stat().st_size for p in dest.iterdir()),flush=True)


if __name__=='__main__':
    if len(sys.argv)!=3:sys.exit('pack.py completed_run new_archive_dir')
    pack(Path(sys.argv[1]),Path(sys.argv[2]))
