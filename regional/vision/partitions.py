"""Audit city separation down to individual rendered exposures, standard library only.

The archive contains a digest per original, including excluded training
exposures. A duplicate image is reported, never silently removed.
"""
from __future__ import annotations
import argparse
from collections import Counter,defaultdict
import csv
from hashlib import sha256
import io
from itertools import combinations
import json
from pathlib import Path
import re


HERE=Path(__file__).resolve().parent
SRC=HERE.parents[1]/'build/regional/vision/corpus/camera'
DEST=HERE/'evidence'
INDEX=DEST/'clips.csv'
LIST=DEST/'frames.csv'
REPORT=DEST/'partitions.json'
BYTES=640*360*3


def check(ok,msg):
    if not ok:raise ValueError(msg)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def read(p):
    with p.open('r',encoding='utf8',newline='') as f:
        yield from csv.DictReader(f)


def clips():
    data=list(read(INDEX))
    check(len(data)==len(set(a['sequence'] for a in data))==40,'different sequence split')
    check(digest(INDEX)==json.loads((DEST/'corpus.json').read_text())['files']['clips.csv'],'clip index')
    return data


def compute():
    text=io.StringIO()
    writer=csv.writer(text,lineterminator='\n')
    writer.writerow(('sequence','frame','rgb_sha256'))
    n=0
    for row in clips():
        k=row['sequence']
        whole=sha256()
        with (SRC/k/'rgb.raw').open('rb') as data:
            for i in range(int(row['frames'])):
                frame=data.read(BYTES)
                check(len(frame)==BYTES,'missing image')
                whole.update(frame)
                writer.writerow((k,i,sha256(frame).hexdigest()))
            check(not data.read(1) and whole.hexdigest()==row['sha_rgb'],'recording mismatch '+k)
        n+=1
        if n%5==0:print('Verified original images in',n,'clips',flush=True)
    return text.getvalue().encode('ascii')


def inspect(data,frames):
    split={r['sequence']:r['split'] for r in data}
    cities=defaultdict(set);sessions=defaultdict(set)
    seen=defaultdict(set)
    counts=Counter()
    for r in data:
        cities[r['split']].add(r['city'])
        sessions[r['split']].add(r['session'])
    for frame in frames:
        k=frame['sequence']
        check(k in split and int(frame['frame'])==counts[k],'missing or extra frame')
        value=frame['rgb_sha256']
        check(bool(re.fullmatch('[a-f0-9]{64}',value)),'bad digest')
        counts[k]+=1
        seen[split[k]].add(value)
    check(counts=={r['sequence']:int(r['frames']) for r in data},'frame totals')
    result={};checks=[]
    for group in sorted(seen):
        n=sum(v for k,v in counts.items() if split[k]==group)
        result[group]=dict(whole_cities=sorted(cities[group]),frames=n,distinct=len(seen[group]),
                           repeated=n-len(seen[group]),sessions=len(sessions[group]))
    for a,b in combinations(sorted(seen),2):
        checks.append(dict(first=a,second=b,cities=len(cities[a]&cities[b]),
                      sessions=len(sessions[a]&sessions[b]),identical_rgb=len(seen[a]&seen[b])))
    check(len(checks)==3,'partitions')
    return dict(by_split=result,comparison=checks,all_frames=sum(counts.values()),
             limitation='Exact bytes only. Similar roads, vehicles, textures and lighting can occur across groups.')


def canary():
    source=[dict(sequence=g,split=g,city=g,session=g,frames=1) for g in ('train','dev','test')]
    records=[dict(sequence=g['sequence'],frame=0,rgb_sha256=sha256(g['city'].encode()).hexdigest()) for g in source]
    records[-1]['rgb_sha256']=records[0]['rgb_sha256']
    result=inspect(source,records)
    check(sum(x['identical_rgb'] for x in result['comparison'])==1,'duplicate detector')
    records[0]['frame']=1
    try:inspect(source,records)
    except ValueError:return
    raise ValueError('frame loss not detected')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--originals',action='store_true',help='Rehash all raw scene exposures in the local archive')
    a=p.parse_args()
    canary()
    if a.originals:
        data=compute()
        if LIST.exists():check(LIST.read_bytes()==data,'image digests changed')
        else:
            with LIST.open('xb') as f:f.write(data)
    result=inspect(clips(),read(LIST))
    result.update(code=digest(Path(__file__)),index=digest(INDEX),hashes=digest(LIST))
    if a.originals and not REPORT.exists():
        with REPORT.open('x',encoding='ascii',newline='\n') as dest:
            json.dump(result,dest,indent=2,sort_keys=True);dest.write('\n')
    check(result==json.loads(REPORT.read_text()),'published split audit')
    print(result['by_split'])
    print(result['comparison'])
    check(not any(row[k] for row in result['comparison'] for k in ('cities','sessions','identical_rgb')),'review possible leakage')


if __name__=='__main__':main()
