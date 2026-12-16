"""Extract two time-synchronized records of railF3's rejected manoeuvre."""
import sys
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(HERE),str(HERE/'checks')]
from audit import EVID,RUNS,check,digest,rows,write_csv,to_json
from records import DTYPE
from incident_ledger import verify_incident


def export():
    p=RUNS/'railF3'
    dst=EVID/'street/railF3'
    audit=json.loads((dst/'audit.json').read_bytes())['files']
    src={k:digest(p/k) for k in ('envelope.csv','cars.bin','pins.csv')}
    check(all(v==audit[k] for k,v in src.items()),'Incident stream changed')
    centre=next(r for r in rows(p/'pins.csv') if r['step']=='416' and r['joint']=='68')
    origin=[float(centre['x']),float(centre['z'])-6.]
    car=np.memmap(p/'cars.bin',dtype=DTYPE,mode='r')
    selected=car[(car['identity']==9698)&(car['t']>=43648)&(car['t']<=47976)]
    samples=dst/'departure_samples.csv'
    write_csv(samples,DTYPE.names,selected.tolist())
    detail=dst/'departure_body.csv'
    body=[r for r in rows(p/'envelope.csv') if r['id']=='15358' and 44030<=int(r['tick'])<44158]
    write_csv(detail,list(body[0]),(v.values() for v in body))
    to_json(dst/'departure_case.json',dict(source=src,world_origin_m=origin,
            note='x and z are local metres. dx and dz are half extents of the projected box. x10 and z10 are world decimetres.',
            **{n.name:digest(n) for n in [samples,detail]}))
    verify_incident(dst)


def export_turnback():
    p=RUNS/'railF4'
    dst=EVID/'street/railF4'
    files=json.loads((dst/'audit.json').read_bytes())['files']
    items={n:digest(p/n) for n in ('cars.bin','near-divider.csv','fleet.csv','life.csv')}
    check(all(files[n]==sha for n,sha in items.items()),'End turn source')
    a=np.memmap(p/'cars.bin',dtype=DTYPE,mode='r')
    lo,hi=np.searchsorted(a['t'],[24080,24257])
    s=a[lo:hi]
    sample=dst/'end_turn.csv'
    write_csv(sample,DTYPE.names,s[s['identity']==4506].tolist())
    to_json(dst/'end_turn.json',dict(source=items,samples=digest(sample),contacts=digest(dst/'near_contacts.csv')))
    from incident_ledger import verify_turnback
    verify_turnback(dst)


if __name__=='__main__':
    export()
    export_turnback()
