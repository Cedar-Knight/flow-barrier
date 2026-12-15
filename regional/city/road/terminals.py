"""Independent replay of the extra approach veto. No path ownership is inferred."""
from collections import defaultdict
from audit import check,rows,write_csv,digest,to_json

def replay(ledger,checks,ends):
    counts=defaultdict(set)
    for v in ends:
        t=v['tick']
        check(1<=t<=len(ledger) and 0<v['unit'] and v['unit'] not in counts[t] and
              v['index']+1==v['count'] and 1<=v['count']<=12 and not v['next'] and
              v['segment'] in (35778,5620,35006,2739) and v['slot']==5 and
              0<=v['offset']<=255,'Malformed curb terminal')
        counts[t].add(v['unit'])
    expected=[r for r in ledger if r['scan']]
    check(len(checks)==len(expected),'Incomplete terminal audit')
    active=[0,0];blocked=[0,0];stopped=[]
    for v,r in zip(checks,expected):
        t=r['tick'];back=r['returning']
        armed=r['state']==1+back and r['before']!=(0 if back else 416)
        n=len(counts.pop(t,()))
        check((v['tick'],v['state'],v['returning'],v['step'],v['units'])==
              (t,r['state'],back,r['before'],r['units']),'Terminal clock mismatch')
        check(v['screen']==int(armed) and v['terminals']==n and v['blocked']==int(n>0) and
              0<=v['path_pending']<=v['units']-n and r['pending']==v['path_pending']+n,
              'Unaccounted terminal or search')
        if armed:active[back]+=1
        if n:
            check(armed and r['before']==r['after'],'Terminal bypass')
            blocked[back]+=1
            if r['due']:stopped.append(t)
    check(not counts,'Terminal without scan')
    return dict(scans=len(checks),terminal_reads=len(ends),screened=active,blocked=blocked,
                stopped_when_due=stopped)

def review(folder,out,ledger):
    marker=folder/'end-guard.txt'
    if not marker.exists():
        check(not (folder/'curb-screen.csv').exists() and not (folder/'curb-ends.csv').exists(),'Unmarked terminal screen')
        return
    check(marker.read_text().strip()=='terminal-v1' and (folder/'arrivals.txt').exists() and
          not (folder/'reverse.txt').exists() and (folder/'rail.txt').read_text().strip() in ('inset-v2','centre-v3','bow-v4'),'Wrong screen profile')
    def load(name):
        return [{k:int(v) for k,v in x.items()} for x in rows(folder/name)]
    a,b=load('curb-screen.csv'),load('curb-ends.csv')
    result=replay(ledger,a,b)
    result['raw']={k:digest(folder/k) for k in ('curb-screen.csv','curb-ends.csv','rail.csv')}
    to_json(out/'terminals.json',result)
    if b:
        write_csv(out/'curb-ends.csv',list(b[0]),(list(v.values()) for v in b))
    write_csv(out/'curb-screen.csv',list(a[0]),(list(v.values()) for v in a))
