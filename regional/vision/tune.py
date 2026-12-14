"""Pick tracking thresholds only from the development city."""
import argparse
import json
from dataclasses import asdict
from score import report_clip,Reference,Settings,WORK,check,combine,results,cache,digest,to_json,write_csv
from prepare import select

GRID=[(.05,.045),(.065,.045),(.08,.045),(.10,.05),(.15,.05),(.21,.05),(.21,.105),(.28,.05),(.28,.09),
      (.35,.075),(.35,.15),(.45,.10),(.45,.21),(.55,.13),(.65,.15)]
TIE=.005


def tune(name,out=None):
    store=WORK/'predictions'/name
    output=WORK/'tuning'/(out or name)
    record=json.loads((store/'run.json').read_text(encoding='ascii'))
    expected=select('dev')
    check([k for k,_ in expected]==[row['key'] for row in record['captures']],'Only tune on the full development list')
    refs=[]
    for rec in record['captures']:
        key=rec['key']
        src=Reference(WORK/'corpus',key)
        check(rec['sha_rgb']==src.audit['sha_rgb'] and rec['output']==digest(store/(key+'.npz')),'Replay changed')
        refs.append((src,cache(store,src)[0]))
    all_rows=[]
    for high,low in GRID:
        cfg=Settings(high=high,low=low)
        total=combine(report_clip(c,cfg,d)[0] for c,d in refs)
        summary=results(total)
        entry=dict(high=high,low=low,**summary)
        all_rows.append(entry)
        print('{high:.3f} {low:.3f} F1={f1:.4f} count={predicted}/{true} WAPE={volume_wape:.3f} queue={queue_mae:.3f}'.format(**entry),flush=True)
    best=max(r['f1'] for r in all_rows)
    choice=min((r for r in all_rows if r['f1']>=best-TIE),key=lambda r:(r['volume_wape'],-r['f1'],r['stock_mae']))
    settings=Settings(choice['high'],choice['low'])
    output.mkdir(parents=True,exist_ok=False)
    write_csv(output/'grid.csv',list(choice),[list(x.values()) for x in all_rows])
    to_json(output/'selected.json',dict(run=name,cache=digest(store/'run.json'),tie=TIE,settings=asdict(settings),
            development=choice))
    print(out or name,'selected',settings,flush=True)
    return settings


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run')
    p.add_argument('--out')
    args=p.parse_args()
    tune(args.run,args.out)
