"""Account for engine diagnostics without distributing user paths or engine logs."""
from pathlib import Path
import argparse
import json
from diagnostics import SUBSETS, inspect_log
from records import check, digest, write_csv
from pack import engine

HERE=Path(__file__).resolve().parents[1]


def report(path,archived=None):
    counters=engine(path)
    if archived:
        m=json.loads((archived/'manifest.json').read_text(encoding='utf8'))
        check(digest(path/'cars.bin')==m['binary_sha256'],'Mismatched capture')
        check(all(v==m[k] for k,v in counters.items()),'Engine counts differ')
    for phase,findings in inspect_log(path):
        if archived and phase==SUBSETS[0]:
            check(sum(findings[k] for k in list(findings)[:5])==0,'Review pre-shutdown exceptions')
        yield phase,findings


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('sessions',nargs='+',help='archive-code=completed-run, use - for excluded')
    ap.add_argument('--out',type=Path,default=HERE/'engine.csv')
    opt=ap.parse_args()
    data=[]
    for spec in opt.sessions:
        code,d=spec.split('=',1)
        path=Path(d)
        sha=digest(path/'player.log')
        archive=HERE/'data'/code if code!='-' else None
        for phase,f in report(path,archive):
            data.append([code,path.name,phase,*f.values(),sha])
    write_csv(opt.out,['map','run','phase',*f.keys(),'engine_log_sha256'],data)
    print('Wrote diagnostics for',len(opt.sessions),'sessions')


if __name__=='__main__':main()
