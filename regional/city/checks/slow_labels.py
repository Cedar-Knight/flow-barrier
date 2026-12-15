"""Read only the compact post-run labels and the frozen tracker decisions."""
import json
import argparse
from collections import Counter
from pathlib import Path
from depth_ledger import check,rows

def identify(samples,estimates):
    estimates=list(estimates)
    lookup={}
    for x in estimates:
        if x['reason']=='road':
            key=x['site'],x['frame'],x['slot']
            check(key not in lookup,'Repeated box assignment')
            lookup[key]=int(x['stopped'])
    state={};groups=Counter()
    for r in sorted(samples,key=lambda v:(int(v['site']),int(v['frame']),int(v['track']))):
        who=r['site'],r['track']
        old=state.get(who)
        state[who]=r
        t=r['site'],r['frame'],r['slot']
        stopped=lookup.pop(t,None)
        check((stopped is not None)==bool(int(r['found'])),'Unmatched occupancy decision')
        groups['targets']+=1
        if old is None or int(old['frame'])+1!=int(r['frame']) or (old['model'],old['sign'])!=(r['model'],r['sign']):
            groups['unpaired']+=1
            continue
        dt=float(r['tick'])-float(old['tick'])
        check(dt>0,'Repeated frame clock')
        if dt>96:
            groups['unpaired']+=1
            continue
        slow=abs(float(r['z'])-float(old['z']))<.1*dt
        groups['paired']+=1
        if slow:groups['slow']+=1
        if stopped:
            groups['caught' if slow else 'false']+=1
        elif slow:
            groups['miss' if stopped is None else 'called_moving']+=1
        else:
            groups['lost_moving' if stopped is None else 'moving']+=1
    check(not lookup,'Unused decision')
    result={k:groups[k] for k in 'targets unpaired paired slow caught false miss called_moving moving lost_moving'.split()}
    result['stopped']=sum(int(r['stopped']) for r in estimates)
    result['unconfirmed']=result['stopped']-result['caught']-result['false']
    check(result['unconfirmed']>=0 and result['targets']==result['unpaired']+result['paired'] and
          result['slow']==sum(result[k] for k in ('caught','miss','called_moving')) and
          result['paired']==result['slow']+result['moving']+result['false']+result['lost_moving'],
          'Slow audit totals')
    return result

def count(base):
    slots={}
    for area in sorted(base.glob('truth-*')):
        site=area.name.split('-')[1]
        for r in rows(area/'bodies.csv.gz'):
            key=site,r['frame'],r['slot']
            check(key not in slots,'Repeated body')
            slots[key]=r
    items=[]
    for r in rows(base/'road.csv'):
        b=slots.pop((r['site'],r['frame'],r['slot']))
        check(r['track']==b['track'] and b['role']=='0','Body identity')
        items.append(dict(r,z=b['z'],model=b['model']))
    data=identify(items,rows(base/'occupancy.csv'))
    fr=list(rows(base/'frames.csv'))
    active=[r for r in fr if int(r['ground'])>0]
    data.update(frames=len(fr),nonempty=len(active),exact_nonempty=sum(int(r['stock_delta'])==0 for r in active),
        empty_overcount=sum(int(r['stock_delta'])>0 and int(r['ground'])==0 for r in fr),
        under=sum(max(0,-int(r['stock_delta'])) for r in fr),over=sum(max(0,int(r['stock_delta'])) for r in fr))
    return data

def audit(base,write=False):
    result=count(base)
    dest=base/'slow.json'
    if write:dest.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf8',newline='\n')
    check(json.loads(dest.read_text(encoding='utf8'))==result,'Slow label summary')
    print(base.name,'slow',result['caught'],'/',result['slow'],'eligible repeats',result['paired'],'/',result['targets'],
          'exact on nonempty',result['exact_nonempty'],'/',result['nonempty'])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run')
    p.add_argument('--write',action='store_true')
    arg=p.parse_args()
    check(arg.run.isalnum(),'Invalid camera run')
    audit(Path(__file__).resolve().parents[1]/'evidence/depth'/arg.run,arg.write)
