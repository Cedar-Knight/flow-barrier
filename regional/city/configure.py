"""Produce per-run inputs without passing observed trajectories to the camera process."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import shutil

CITY=Path(__file__).resolve().parent
BUILD=CITY.parents[1]/'build/regional'
def table(file):
    with (CITY/'plan'/file).open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))

def camera_rows(anchor,layout):
    poses=table('poses.csv')
    fixed=next(r for r in poses if int(r['segment'])==anchor)
    def dist(row):return math.dist(*(list(map(float,(r[k] for k in 'xz'))) for r in (row,fixed)))
    ranked=sorted(poses,key=lambda r:(dist(r),r!=fixed,int(r['index']))) if layout in ('Near','Distinct') else [fixed]+[r for r in poses if r!=fixed]
    if layout in ('Near','Ranked'):return ranked
    # Do not count opposed views at an identical mast as independent locations.
    # In this diagnostic, retain the first orientation and document the choice.
    chosen=[]
    for row in ranked:
        if all(math.hypot(float(row['x'])-float(item['x']),float(row['z'])-float(item['z']))>18 for item in chosen):
            chosen.append(row)
    if not chosen or chosen[0]!=fixed:raise ValueError('Primary orientation dropped')
    return chosen

def put(path,*records):
    with path.open('x',encoding='ascii',newline='\n') as f:
        for row in records:f.write(str(row)+'\n')

def configure(dest,mode,index,request,hold,drop,budgets,readers,period,rig,layout,workers,device):
    n=int((dest/'survey.txt').read_text().splitlines()[1])
    rows=[v for v in table('streets.csv') if v['screen']=='test']
    entry=rows[index]
    if mode=='View':
        put(dest/'focus.txt',entry['segments'],entry['nodes'],entry['length'])
    elif mode=='Street':
        if request+hold+1200>=n or request%32 or hold%32:raise ValueError('Street timing')
        put(dest/'street.txt',entry['segments'],entry['nodes'],request,hold,drop)
    elif mode=='Camera':
        parts=list(map(int,budgets.split(',')))
        count=max(parts)
        if min(parts)<1 or count>80 or n%len(parts) or n//len(parts)<256:raise ValueError('Camera blocks')
        poses=camera_rows(int(entry['segments'].split()[0]),layout)
        if len(poses)<count:raise ValueError('Not enough calibrated mounts')
        with (dest/'poses.csv').open('x',encoding='ascii',newline='') as f:
            w=csv.DictWriter(f,fieldnames=poses[0].keys(),lineterminator='\n')
            w.writeheader();w.writerows(poses[:count])
        put(dest/'optics.txt',budgets,n//len(parts),readers,period,rig)
        profile=json.loads((BUILD/'sight/sealed/profile.json').read_text())
        put(dest/'lens.txt',profile['threads'],profile['high'],profile['low'])
        put(dest/'workers.txt',workers)
        put(dest/'device.txt',device)
        paths=sorted((BUILD/'city/optics/camera').glob('*'))
        manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        put(dest/'worker.json',json.dumps(manifest,indent=2,sort_keys=True))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('dest',type=Path)
    p.add_argument('mode',choices=('Street','Camera','View'))
    p.add_argument('index',type=int)
    p.add_argument('request',type=int)
    p.add_argument('hold',type=int)
    p.add_argument('drop',type=int)
    p.add_argument('budgets')
    p.add_argument('readers',type=int)
    p.add_argument('period',type=int)
    p.add_argument('rig',type=int)
    p.add_argument('layout',choices=['Near','Ranked','Distinct','Spread'])
    p.add_argument('workers',type=int)
    p.add_argument('device',choices=['auto','npu','cpu'])
    configure(**vars(p.parse_args()))
