"""Reconstruct the original and mapped four-lane votes from separate archives."""
from pathlib import Path
import argparse
from busy_views import IMAGES,OUTPUT,select,BASE,REG,OUT,read,records,ensure,put,digest,encode
from judge import replay,table,compare

PRIOR=REG/'sight/shadow'
CHECK=OUT/'busy.json'
LEDGER=OUT/'busy-polls.csv'


def recover(compiled):
    setup=select()
    original=records(PRIOR/'motion.csv')
    prior=records(PRIOR/'alternatives.csv')
    remapped=records(OUTPUT)
    merged=[]
    for key in sorted(setup):
        same=lambda data:[r for r in data if r['clip']==key]
        base,road=[replay(IMAGES,key,same(src),compiled,count=896)[0] for src in (original,remapped)]
        for u,v,old in zip(base,road,same(prior),strict=True):
            ensure(all(str(u[k])==old[k] for k in old),'earlier rule drift at '+key)
            ensure(all(u[k]==v[k] for k in ('frame','t','ref_f','ref_b','ref','stamp','usable')),'new reference')
            merged.append(dict(**u,road=v['base'],road_f=v['base_f'],road_b=v['base_b'],
                               both=v['slow'],both_f=v['slow_f'],both_b=v['slow_b']))
    ensure(len(merged)==391 and len(remapped)==8960,'wrong population')
    all_groups={}
    for section in ['all','crew','dam',*sorted(setup)]:
        local=[v for v in merged if section=='all' or v['clip'].startswith(section)]
        remap=[dict(base=r['road'],slow=r['both'],ref=r['ref'],**{k+'_'+f:r[x+'_'+f]
                  for k,x in [('base','road'),('slow','both'),('ref','ref')] for f in 'fb'}) for r in local]
        before=compare(local)
        after=compare(remap)
        all_groups[section]=dict(polls=len(local),base=before['base'],road=after['base'],
                                 slow=before['slow'],both=after['slow'],
                                 changed_width=sum(r['base']!=r['road'] for r in local),
                                 changed_combined=sum(r['base']!=r['both'] for r in local))
    files=[PRIOR/'motion.csv',PRIOR/'alternatives.csv',OUTPUT,REG/'curb/mixed-plan.md']
    return dict(sites=setup,results=all_groups,inputs={k.name:digest(k) for k in files},
                compiled_calls=6*len(merged)),table(merged)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true')
    a=p.parse_args()
    result,ledger=recover(BASE/'sight/Trace.exe' if a.write else None)
    if a.write:put(LEDGER,ledger)
    ensure(LEDGER.read_bytes()==ledger.encode('ascii'),'poll table')
    result['polls']=digest(LEDGER)
    if a.write:put(CHECK,encode(result))
    ensure(read(CHECK)==result,'changed scores')
    print(result['results']['all'])
