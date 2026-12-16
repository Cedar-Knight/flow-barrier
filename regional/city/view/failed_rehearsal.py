"""Archive game errors without creating a selectable playback receipt."""
from pathlib import Path
from collections import Counter
import sys
import re

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit import audit,EVID,RUNS,rows,check,digest,to_json,write_csv


def reject(name):
    check(name.isalnum() and name.startswith('cinema'),'Expected a rehearsal')
    p=RUNS/name
    dst=EVID/'view'/name
    check((p/'capture.txt').read_text().strip()=='Rehearsal' and not (dst/'view.json').exists(),
          'Unexpected capture mode or an existing validated record')
    summary=audit(p,require_clean=False)
    failures=summary['diagnostics']['before_shutdown']['exceptions']
    engine=(p/'player.log').read_text(encoding='utf8',errors='replace')
    origins=Counter(re.findall(r'^(\w+Exception).*?\n  at ([^\(\s]+)',engine,re.M))
    check(failures>0 and sum(origins.values())==failures,'Unclassified error')
    log=list(rows(p/'scene.csv'))
    check(log and all(int(r['index'])==i for i,r in enumerate(log)),'Unclassified film')
    write_csv(dst/'scene.csv',list(log[0]),(v.values() for v in log))
    to_json(dst/'rejected.json',dict(run=name,accepted=False,frames=len(log),elapsed_s=float(log[-1]['seconds']),
            reason='Engine exceptions while the clip played',
            exceptions=[dict(kind=k,method=m,count=n) for (k,m),n in origins.items()],
            files={item:digest(p/item) for item in ('player.log','survey.log','scene.csv')},
            ledger=digest(dst/'scene.csv')))
    to_json(dst/'audit.json',summary)
    print(name,'REJECTED',origins)


if __name__=='__main__':reject(sys.argv[1])
