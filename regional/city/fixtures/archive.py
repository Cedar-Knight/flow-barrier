"""Keep calibration attempts, including invalid ones, separate from traffic trials."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'checks'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit import audit,check,EVID,RUNS,rows,digest,write_csv,to_json
from fixture_ledger import lookup
from band import gauge


def store(name):
    check(name.startswith('fixture') and name[7:].isdigit(),'Survey label')
    raw=RUNS/name
    lab=audit(raw)
    log=(raw/'survey.log').read_text(encoding='utf-8')
    check(lab['mode']=='View' and (raw/'capture.txt').read_text().strip()=='Fixtures' and
          'Fixture lamp observations=24 measured=True' in log and 'Fixture survey finished views=12' in log and
          'Band sample error' not in log,'No lamp or different observed meshes')
    target=EVID/'fixtures/metrology'/name
    target.mkdir(parents=True,exist_ok=True)
    names=['fixtures.csv','stations.csv','light-base.csv']
    for f in names:
        data=list(rows(raw/f))
        write_csv(target/f,list(data[0]),(list(r.values()) for r in data))
    def key(r):
        return (int(r['shot']),lookup(r),r['scale'],r['metres_h'])
    def keys(p):
        return sorted(key(r) for r in rows(p/'fixtures.csv') if r['name']=='Avenue Light')
    check(keys(target)==keys(EVID/'fixtures/fixture01'),'Different lamp sites')
    try:
        result=gauge(data)
        reason=''
    except ValueError as e:
        result=None
        reason=str(e)
    print(name,result or reason)
    other=names+[f'station-{i}.png' for i in range(12)]+['survey.log','versions.csv']
    to_json(target/'summary.json',dict(run=name,result=result,exclusion=reason,
        files={n:digest(target/n) for n in names},raw={n:digest(raw/n) for n in other}))


if __name__=='__main__':
    for name in sys.argv[1:]:store(name)
