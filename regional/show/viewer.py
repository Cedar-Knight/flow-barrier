"""Build the file-only film companion using the exact recorded frame index."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OUTPUT=ROOT/'output'
TRIALS=HERE/'evidence'


def load(path):
    with path.open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))


def data(root, film):
    rows=load(root/'rounds.csv')
    movie=json.loads(film.read_text(encoding='ascii'))
    source=OUTPUT/movie['file']
    with source.open('rb') as f:
        checksum=hashlib.sha256()
        for chunk in iter(lambda:f.read(2**22),b''):
            checksum.update(chunk)
    if checksum.hexdigest()!=movie['clip_sha256'] or movie['fps']!=30:
        raise ValueError('video differs from verified export')
    sessions=[]
    start=0
    for src in movie['sources']:
        path=root/src['session']
        outcome,=[r for r in rows if r['session']==path.name]
        parts=[r for r in movie['chapters'] if r['session']==path.name]
        table=path/'frames.csv'
        if hashlib.sha256(table.read_bytes()).hexdigest()!=src['table_sha256']:
            raise ValueError('different ledger')
        index=load(table)
        run,=path.glob('run-*')
        votes=load(run/'votes.csv')
        frames=[]
        for i,r in enumerate(index):
            ch=next(j for j,c in enumerate(parts) if c['start']<=start+i<c['end'])
            if ch and parts[ch]['phase']!=r['step']:
                raise ValueError('chapter boundary')
            frames.append([int(r[k]) for k in ('simulation_frame','fixed_wait','tidal_wait',
                                               'fixed_passed','tidal_passed','split')]+
                          [ch,round(100*float(r['progress']))])
        zones=[[int(r['t']),int(r['west']),int(r['east'])] for r in votes]
        sessions.append(dict(start=start,frames=frames,result=outcome,chapters=parts,votes=zones))
        start+=len(frames)
    cells=[r for r in rows if r['role']=='factorial']
    if len(cells)!=12 or start!=movie['decoded'] or len(sessions)!=2:
        raise ValueError('incomplete comparison')
    return dict(clips=sessions,cells=cells,frames=start,fps=movie['fps'],sha=movie['clip_sha256'])


def render(root,target,film):
    payload=json.dumps(data(root,film),ensure_ascii=True,separators=(',',':')).replace('<','\\u003c')
    page=(HERE/'viewer.html').read_text(encoding='utf8')
    if page.count('/*study*/null')!=1:
        raise ValueError('insertion mark')
    target.write_text(page.replace('/*study*/null',payload),encoding='utf8',newline='\n')
    print(target.name,target.stat().st_size)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,default=TRIALS)
    ap.add_argument('--target',type=Path,default=OUTPUT/'Tidal-Regional.html')
    args=ap.parse_args()
    render(args.root,args.target,args.root/'movie.json')
