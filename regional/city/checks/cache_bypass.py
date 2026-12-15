"""Save the actual native pin stream and measured lamp gaps with the road audit."""
from pathlib import Path
import gzip
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit import check,digest,rows,write_csv,to_json


def archive(folder,root):
    out=root/'fixtures/bypass'/folder.name
    log=(folder/'survey.log').read_text(encoding='utf-8-sig')
    check('Surveyed lamp screen passed 8 x 417 poses' in log,'No lamp veto')
    version={r['name']:r['sha256'].lower() for r in rows(folder/'versions.csv')}
    check(version['lamp-gate.csv']==digest(folder/'lamp-gate.csv')==digest(root/'fixtures/lamp-gate.csv') and
          digest(root/'fixtures/gate.json')==version['gate.json'],'Wrong fixture list')
    data=list(rows(folder/'lamp-check.csv'))
    check(len(data)==8 and min(float(r['gap_m']) for r in data)>.05,'Gate rejected')
    write_csv(out/'lamp-check.csv',list(data[0]),[list(r.values()) for r in data])
    raw=folder/'pins.csv'
    (out/'pins.csv.gz').write_bytes(gzip.compress(raw.read_bytes(),compresslevel=6,mtime=0))
    to_json(out/'result.json',dict(trial=folder.name,gate=version['lamp-gate.csv'],pins=digest(raw),
             checks=digest(out/'lamp-check.csv'),raw=digest(folder/'lamp-check.csv'),
             control=version['Lamps.cs'],min_gap_m=min(float(q['gap_m']) for q in data)))
