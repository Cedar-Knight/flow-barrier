"""Archive the actual template test, including any unsupported representation."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'checks'))
from audit import audit,check,EVID,RUNS,rows,digest,write_csv,to_json
from section_ledger import evaluate,verify


def build(name):
    check(name.isalnum(),'Name')
    p=RUNS/name
    log=(p/'survey.log').read_text(encoding='utf8')
    check(audit(p)['mode']=='View' and (p/'capture.txt').read_text().strip()=='Fixtures' and
          'Template height probes' in log and 'Template probe failure' not in log and
          'Fixture survey finished views=12' in log,'Survey failed')
    target=EVID/'fixtures/grade'/name
    names=['template.csv','crossfalls.csv','fixtures.csv','materials.csv']
    if name!='grade01':names.extend(['alignment.csv','samples-y.csv'])
    for n in names:
        a=list(rows(p/n))
        write_csv(target/n,list(a[0]),(q.values() for q in a))
    body=evaluate(target,EVID/'fixtures/fixture01')
    print(body)
    to_json(target/'result.json',dict(run=name,test=body,files={n:digest(target/n) for n in names},
         raw={n:digest(p/n) for n in names+['versions.csv','survey.log','stations.csv']}))
    verify(EVID)


if __name__=='__main__':build(sys.argv[1])
