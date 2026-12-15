"""Match only the common initial eligibility check in two fresh scenarios.

Vehicle slots are recyclable. Match the slot, model, origin, destination,
initial route and request time together. This is a falsification check on
claims about lost agents, not a paired causal estimate of travel savings.
"""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from accounts import RUNS,EVID,rows,policy,check,to_json,rows_out

KEY='requested vehicle model source target original'.split()

def initial(folder):
    shadow=(folder/'shadow.txt').exists()
    r=(folder/'street.txt').read_text().splitlines()
    start,hold,drop=map(int,r[2:])
    eligible=((start+max(128,drop)+127)//128)*128
    # The first observation only seeds the two-sample target test.
    if policy(folder) in ('Verified','Civil','Stable'):eligible+=128
    observed=defaultdict(list)
    for row in rows(folder/'reroutes.csv'):
        if int(row['requested'])==eligible:
            k=tuple(int(row[key]) for key in KEY)
            observed[k].append(row)
    terminals={int(r['identity']):r for r in rows(folder/'terminals.csv')}
    entries={}
    for k,seq in observed.items():
        q,*follow=seq
        check(q['action']==('SHADOW' if shadow else 'REQUEST') and q['same']=='1','Unexpected request')
        check([int(r['tick'])-eligible for r in follow]==list(range(32,257,32)),'Incomplete follow-up')
        check(len({r['identity'] for r in seq})==1,'Cohort identity changed')
        i=int(q['identity'])
        lost=any(r['same']=='0' for r in follow)
        end=terminals.get(i,{}) if lost else {}
        d=int(end.get('distance10',-1))
        entries[k]=dict(identity=i,distance=float(q['distance']),speed=float(q['speed']),
            outcome=end.get('status','lost' if lost else 'tracked'),last_tick=end.get('last_tick',''),
            terminal_distance=d/10 if d>=0 else '',at256_uses=follow[-1]['still_uses'] if not lost else '')
    check(entries,'No candidate at the first common check')
    return (r[0],r[1],eligible,policy(folder)),entries

def report(a,b,output,allow_blocked=False):
    check(not (a/'shadow.txt').exists() and (b/'shadow.txt').exists(),'Place action before control')
    join,left=initial(a);same,right=initial(b)
    check(join==same,'Non-comparable screen, position or time')
    check((a/'signals.txt').exists()==(b/'signals.txt').exists(),'Different signal plans')
    check((a/'lanes.csv').read_bytes()==(b/'lanes.csv').read_bytes(),'Lane mismatch')
    # NetSegment.Flags also carries the runtime traffic/crossing state
    # (both endpoints). Preserve and report differences in those four bits.
    difference=[];blocked=[]
    for x,y in zip(rows(a/'segments.csv'),rows(b/'segments.csv'),strict=True):
        p,q=int(x.pop('flags')),int(y.pop('flags'))
        check(x==y and (p^q)&~(4096|8192|16384|32768|2097152)==0,'Topology mismatch')
        row=dict(segment=int(x['segment']),action=p,shadow=q)
        if (p^q)&2097152:blocked.append(row)
        if (p^q)&61440:difference.append(row)
    check(not blocked or allow_blocked,'Blocked state differs, use --allow-blocked for descriptive matching')
    shared=set(left)&set(right)
    check(shared,'No common bookings')
    items=[]
    for k in sorted(set(left)|set(right)):
        item=dict(zip(KEY,k),paired=int(k in shared))
        for stem,tbl in (('action',left),('shadow',right)):
            for field in next(iter(tbl.values())):
                item[stem+'_'+field]=tbl.get(k,{}).get(field,'')
        items.append(item)
    outcomes=Counter((left[k]['outcome'],right[k]['outcome']) for k in shared)
    stats=dict(action=a.name,shadow=b.name,planned_tick=join[2],common_segments=join[0],screen=join[-1],signal_differences=difference,
        blocked_differences=blocked,descriptive_only=True,
        candidates_action=len(left),candidates_shadow=len(right),matched=len(shared),
        outcomes=[dict(action=u,shadow=v,count=n) for (u,v),n in sorted(outcomes.items())])
    rows_out(output/'initial.csv',items)
    to_json(output/'matched.json',stats)
    print(stats)
    return items

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action');parser.add_argument('control')
    parser.add_argument('--out',type=Path,default=EVID/'street')
    parser.add_argument('--allow-blocked',action='store_true')
    opt=parser.parse_args()
    for name in (opt.action,opt.control):check(name.replace('-','').replace('_','').isalnum(),'Run label')
    report(RUNS/opt.action,RUNS/opt.control,opt.out/(opt.action+'-'+opt.control),opt.allow_blocked)
