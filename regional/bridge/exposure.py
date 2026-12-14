"""Supplementary check on clock and weather readings from paired camera renders.

The rendering reference and the simulation counter are different clocks.
Do not drop or relabel exposures based on the latter.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
from hashlib import sha256
from pathlib import Path

REG=Path(__file__).resolve().parents[1]
RUN=REG.parent/'build/regional'
OUT=REG/'bridge/evidence/exposure.json'
SAME='frame unity reference timer offset fov draws proof'.split()
TRACK='game hour rain fog cloud wet night exposure'.split()


def read(p):
    return json.loads(p.read_bytes())


def table(p):
    digest=sha256(p.read_bytes()).hexdigest()
    if digest!=read(p.parent/'summary.json')['files'][p.name]:
        raise ValueError('table hash mismatch '+str(p))
    with gzip.open(p,'rt',encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))


def summarize(label):
    layout=read(REG/label/'layout.json')
    report=read(REG/label/'evidence/summary.json')
    root=RUN/label/report['name']/'corpus/score'
    dataset={}
    for pair in layout['pairs']:
        high,low=[table(root/pair[v]/'frames.csv.gz') for v in ('high','low')]
        if len(high)!=len(low) or len(high)!=512:
            raise ValueError('unexpected exposure count')
        first=next(x.split(',')[0] for x in layout['batch'] if x.split(',')[0] in [pair['high'],pair['low']])
        for i,(a,b) in enumerate(zip(high,low,strict=True)):
            if any(a[k]!=b[k] for k in SAME) or int(a['frame'])!=i:
                raise ValueError('unmatched exposure '+str(i))
        data={}
        for k in TRACK:
            diffs=[abs(float(a[k])-float(b[k])) for a,b in zip(high,low,strict=True)]
            if k=='hour':
                diffs=[min(x,24-x) for x in diffs]
            data[k]=dict(changed=sum(x>0 for x in diffs),max_abs=round(max(diffs),8))
        dataset[pair['id']]=dict(first=first,n=len(high),segment=pair['segment'],readings=data)
    return dataset


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    p=parser.parse_args()
    result={area:summarize(area) for area in ['bridge','confirm']}
    for k,batch in result.items():
        print(k,sum(x['n'] for x in batch.values()),'same render references',
              {f:(sum(x['readings'][f]['changed'] for x in batch.values()),
                  max(x['readings'][f]['max_abs'] for x in batch.values())) for f in TRACK})
    if p.write:
        OUT.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n',encoding='ascii',newline='\n')
    if read(OUT)!=result:
        raise ValueError('exposure summary changed')


if __name__=='__main__':
    main()
