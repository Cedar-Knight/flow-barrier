"""Small evidence extracts for curb-side trip starts and prior use of the donor lane."""
from pathlib import Path
import sys,json,gzip
import numpy as np
CITY=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(CITY),str(CITY/'checks')]
from audit import EVID,RUNS,check,digest,rows,write_csv,to_json
from records import DTYPE
from access_ledger import describe,recovery


def build(run):
    f=RUNS/run
    h=EVID/'street'/run
    a=json.loads((h/'account.json').read_bytes())
    check(a['site']=='35778 5620 35006 2739' and a['withdrawn'],'Different road or no access period')
    raw=json.loads((h/'audit.json').read_bytes())['files']
    inputs={s:digest(f/s) for s in ('cars.bin','life.csv','actions.csv')}
    check(all(raw[k]==v for k,v in inputs.items()),'Cohort inputs')
    kind=[r for r in rows(f/'life.csv') if r['kind']=='enter']
    ids={int(r['identity']):r for r in kind}
    check(len(ids)==len(kind) and min(ids)==1 and max(ids)==len(ids),'Cohort order')
    through=set()
    if a.get('linked'):
        through={int(r['identity']) for r in rows(h/'vehicles.csv') if r['phase']=='borrowed' and r['linked']=='1'}
    ix=np.full(1+max(ids),-1,dtype=np.int64)
    cars=np.memmap(f/'cars.bin',dtype=DTYPE,mode='r')
    note=[]
    # Bounded chunks keep the collector light enough to leave the game in the background.
    for offset in range(0,len(cars),262144):
        sub=cars[offset:offset+262144]
        keys=sub['identity']
        values,index=np.unique(keys,return_index=True)
        new=ix[values]<0
        ix[values[new]]=index[new]+offset
        if through:note.extend(sub[np.isin(keys,list(through))].tolist())
    starts=[]
    for n,r in ids.items():
        if ix[n]<0:continue
        sample=cars[ix[n]]
        check(int(sample['vehicle'])==int(r['id']) and int(sample['t'])>=int(r['tick']),'Lifetime mismatch')
        starts.append((n,r['tick'],*[int(sample[k]) for k in ('t','vehicle','segment','slot','x10','z10')]))
    leaf=h/'first_positions.csv'
    write_csv(leaf,'identity start t vehicle segment slot x10 z10',starts)
    history=h/'linked_paths.csv'
    write_csv(history,DTYPE.names,note)
    checks=(f/'checks.csv').read_bytes()
    (h/'opening_checks.csv.gz').write_bytes(gzip.compress(checks,compresslevel=6,mtime=0))
    if a['cancelled']:
        after=cars[cars['t']>a['cancelled']]
        selected=after[(after['slot']==7)&np.isin(after['segment'],[35778,5620,35006,2739])]
        samples=h/'after_cancel.csv'
        write_csv(samples,DTYPE.names,selected.tolist())
        to_json(h/'recovered.json',dict(origin=inputs['cars.bin'],samples=digest(samples),screen=recovery(h)))
    result=describe(h)
    to_json(h/'cohort.json',dict(source=inputs,first=digest(leaf),paths=digest(history),summary=result))
    print(run,result,flush=True)


if __name__=='__main__':
    for name in sys.argv[1:]:
        check(name.isalnum(),'Trial name')
        build(name)
