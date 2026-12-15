"""Evidence for adjacent-lane reservations already extending onto the test road.

A match needs the same simulation tick and a path unit visible in the vehicle's
current or next path record. Deeper links stay unassigned. Identity stays in
this evaluation code, outside the controller and its observation stream.
"""
from pathlib import Path
from collections import defaultdict
import sys
import numpy as np
CITY=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(CITY),str(CITY/'checks')]
from audit import EVID,RUNS,check,digest,rows,write_csv,to_json
from records import DTYPE
from access_ledger import read,terminal_summary


def build(name):
    check(name.isalnum(),'Bad experiment name')
    p=RUNS/name
    q=EVID/'street'/name
    account=read(q/'account.json')
    check(account['end_guard'],'This treatment did not log the curb guard')
    raw=read(q/'audit.json')['files']
    proof={n:digest(p/n) for n in ('cars.bin','fleet.csv','life.csv','segments.csv','curb-ends.csv','strip.csv')}
    check(all(raw[k]==v for k,v in proof.items()),'Unmatched holding data')
    types={int(r['id']):r['name'] for r in rows(p/'fleet.csv')}
    roads={int(r['segment']):r['road'] for r in rows(p/'segments.csv')}
    ids={int(r['identity']):types[int(r['model'])] for r in rows(p/'life.csv') if r['kind']=='enter'}
    ends={(int(r['tick']),int(r['unit'])) for r in rows(p/'curb-ends.csv') if int(r['tick'])%32==0}
    wanted=list(set(n for _,n in ends))
    matches=defaultdict(list)
    if ends:
        cars=np.memmap(p/'cars.bin',mode='r',dtype=DTYPE)
        for k in range(0,len(cars),262144):
            patch=cars[k:k+262144]
            sample=patch[patch['t']%32==0]
            subset=sample[np.isin(sample['path'],wanted)|np.isin(sample['next_unit'],wanted)]
            for r in subset:
                t=int(r['t'])
                for u in {int(r['path']),int(r['next_unit'])}:
                    if (t,u) in ends:
                        matches[t,u].append(tuple([t,u,ids[int(r['identity'])],roads.get(int(r['segment']),'unknown')]+
                          [int(r[v]) for v in ('identity','vehicle','segment','path','next_unit','x10','z10')]))
    file=q/'terminal_matches.csv'
    write_csv(file,'tick unit model road identity vehicle segment path next_unit x10 z10',
              (r for key in sorted(matches) for r in matches[key]))
    summary=terminal_summary(q)
    print(name,summary)
    to_json(q/'terminal_matches.json',dict(source=proof,excerpts=digest(file),summary=summary))


if __name__=='__main__':
    for name in sys.argv[1:]:build(name)
