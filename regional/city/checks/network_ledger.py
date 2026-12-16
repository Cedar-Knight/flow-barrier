"""Independent road geometry check. Reads no vehicle or trajectory data."""
from collections import defaultdict
from math import dist
from pathlib import Path
from depth_ledger import rows,check,value,digest


def unique(folder,name,key):
    result={}
    for row in rows(folder/(name+'.csv')):
        k=int(row[key])
        check(k not in result,'Duplicate '+name)
        result[k]=row
    return result


def network(folder):
    nodes=unique(folder,'nodes','node')
    roads=unique(folder,'segments','segment')
    lanes=unique(folder,'lanes','id')
    connected=defaultdict(set)
    groups=defaultdict(list)
    end={}
    for k,s in roads.items():
        a,b=int(s['a']),int(s['b'])
        check(a in nodes and b in nodes and a!=b and float(s['length'])>0,'Road ends')
        end[k]=a,b
    for lane in lanes.values():
        k=int(lane['segment'])
        a,b=int(lane['a']),int(lane['b'])
        right_to_left=bool(int(lane['direction'])&2)!=bool(int(roads[k]['invert']))
        check((a,b)==(end[k][::-1] if right_to_left else end[k]),'Lane orientation')
        groups[k,a].append(lane)
        connected[a].add(k)
        connected[b].add(k)
    turns=external=0
    for turn in rows(folder/'turns.csv'):
        a,b=int(turn['lane']),int(turn['target'])
        check(lanes[a]['b']==turn['node'],'Turn origin')
        if b in lanes:
            check(lanes[b]['a']==turn['node'] and lanes[b]['segment']==turn['to_segment'],'Turn destination')
        else:external+=1
        turns+=1
    allowed={k for k,s in roads.items() if s['road'].startswith('Medium Road') and s['restricted']=='0'
        and all(len(groups[k,v])==2 and all(z['passenger']=='1' for z in groups[k,v]) for v in end[k])}
    through={v for v,r in nodes.items() if all(r[f]=='0' for f in ('lights','junction','limit'))
             and len(connected[v])==2 and connected[v]<=allowed and len({roads[k]['road'] for k in connected[v]})==1}
    # Reconstruct components by joining corresponding ends. Skip rings and single roads.
    neighbour={}
    for v in through:
        u,w=connected[v]
        neighbour[u,v]=w
        neighbour[w,v]=u
    used=set()
    paths={}
    for first in sorted(allowed):
        starts=[v for v in end[first] if v not in through]
        if not starts or first in used:continue
        chain=[];joints=[min(starts)]
        k=first
        while k is not None:
            check(k not in used,'Repeated road')
            used.add(k);chain.append(k)
            a,b=end[k]
            joints.append(a if b==joints[-1] else b)
            k=neighbour.get((k,joints[-1]))
        if len(chain)<2 or joints[0]==joints[-1]:continue
        p=[tuple(float(nodes[v][j]) for j in 'xyz') for v in joints]
        length=sum(float(roads[k]['length']) for k in chain)
        strength=round(dist(p[0],p[-1])/sum(dist(a,b) for a,b in zip(p,p[1:])),4)
        slope=round(max(abs(a[1]-b[1])/dist(a,b) for a,b in zip(p,p[1:])),4)
        ok=length>=100 and strength>=.985 and slope<=.07
        standard=all(roads[k]['road']=='Medium Road' for k in chain)
        same=all(abs(min(abs(float(z['lateral'])) for z in groups[k,v])-4.5)<=.1 for k in chain for v in end[k])
        candidate=ok and standard and same and len(chain)<=6
        paths[tuple(chain)]=(tuple(joints),round(length,4),strength,slope,standard,same,ok,candidate,
                             candidate and length>=327.98)
    return (len(nodes),len(roads),len(lanes)),paths,turns,external


def verify(folder):
    source=value(folder/'sources.json')['inputs']
    records=list(rows(folder/'chains.csv'))
    summaries=list(rows(folder/'cities.csv'))
    check(set(source)=={r['city'] for r in summaries}==set('fix crew dam ferry garden'.split()),'Network list')
    count=turns=external=0
    for summary in summaries:
        key=summary['city']
        sub=folder.parents[3]/'data'/key
        check(set(source[key])=={'nodes.csv','segments.csv','lanes.csv','turns.csv'} and
              all(digest(sub/name)==d for name,d in source[key].items()),'Changed network '+key)
        size,chains,n,q=network(sub)
        check(tuple(int(summary[k]) for k in ['nodes','segments','lanes'])==size,'Network dimension '+key)
        for row in records:
            if row['city']!=key:continue
            route=tuple(map(int,row['segments'].split()))
            expect=(tuple(map(int,row['nodes'].split())),
                    *(float(row[f]) for f in ['length','straight','max_grade']),
                    *(int(row[f]) for f in ['standard','two_donors_at_4_5m','shape','candidate','long_enough']))
            check(chains.pop(route,None)==expect,'Street geometry '+key+' '+row['segments'])
            count+=1
        check(not chains,'Undeclared routes '+key)
        turns+=n;external+=q
    check(count==len(records)==67,'Missing roads')
    print('Street geometry',len(summaries),'maps,',count,'chains,',turns,'turn rows,',external,'external targets')


if __name__=='__main__':verify(Path(__file__).resolve().parents[1]/'evidence/siting/layouts')
