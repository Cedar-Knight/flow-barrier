"""Topology only. Count potential 2+2 streets without opening any vehicle records."""
from pathlib import Path
import sys
import json
import math
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from audit import EVID,digest,write_csv,to_json,check,rows
from sites import Graph,chains

def describe(g,sections,nodes):
    pts=[(g.nodes[n].x,g.nodes[n].y,g.nodes[n].z) for n in nodes]
    lengths=[math.dist(a,b) for a,b in zip(pts,pts[1:])]
    total=sum(g.segs[k].length for k in sections)
    grade=max(abs(a[1]-b[1])/l for a,b,l in zip(pts,pts[1:],lengths))
    straight=math.dist(pts[0],pts[-1])/sum(lengths)
    shape=total>=100 and round(grade,4)<=.07 and round(straight,4)>=.985
    net=all(g.segs[k].road=='Medium Road' for k in sections)
    cross=all(abs(min(abs(g.lanes[j].lateral) for j in g.bucket[k*2+d])-4.5)<=.1
              for k in sections for d in (0,1))
    compatible=shape and net and cross and 2<=len(sections)<=6
    return dict(segments=' '.join(map(str,sections)),nodes=' '.join(map(str,nodes)),
        length=round(total,4),straight=round(straight,4),max_grade=round(grade,4),
        standard=int(net),two_donors_at_4_5m=int(cross),shape=int(shape),candidate=int(compatible),
        long_enough=int(bool(compatible and total>=328-.02)))

def inventory():
    facts=[];links=[];source={}
    for name in ('fix','crew','dam','ferry','garden'):
        root=HERE.parents[1]/'data'/name
        manifest=json.loads((root/'manifest.json').read_text(encoding='utf-8-sig'))
        network={k:digest(root/k) for k in ('nodes.csv','segments.csv','lanes.csv','turns.csv')}
        check(all(manifest['files'][k]==v for k,v in network.items()),'Changed snapshot '+name)
        source[name]=network
        g=Graph(root)
        records=[dict(city=name,**describe(g,ss,nn)) for ss,nn in chains(g)]
        if name=='fix':
            reference=list(rows(HERE/'streets.csv'))
            check(len(records)==len(reference)==35,'Discovery road count')
            def key(r):return tuple(sorted(map(int,r['segments'].split())))
            saved={key(r):r for r in reference}
            for row in records:
                original=saved.pop(key(row))
                check(row['straight']==float(original['straight']) and row['max_grade']==float(original['grade']),'Geometry discrepancy')
                if original['screen']=='test':check(row['candidate'],'Lost a tested street')
                row['trial']=int(row['segments'] in ('35778 5620 35006 2739','2739 35006 5620 35778'))
            check(sum(r['trial'] for r in records)==1 and not saved,'Original test chain')
        else:
            for r in records:r['trial']=0
        entry=dict(city=name,scenario=manifest['scenario'],nodes=len(g.nodes),segments=len(g.segs),lanes=len(g.lanes),
                   chains=len(records),**{k:sum(r[k] for r in records) for k in ('shape','candidate','long_enough','trial')})
        facts.append(entry);links+=records
        print(entry)
    dst=EVID/'siting/layouts'
    dst.mkdir(exist_ok=True,parents=True)
    for name,values in [('cities',facts),('chains',links)]:
        write_csv(dst/(name+'.csv'),list(values[0]),(list(v.values()) for v in values))
    to_json(dst/'sources.json',dict(inputs=source,interpretation='Geometry only. No traffic, clearance or actuation test.',
              digests={k:digest(dst/k) for k in ('cities.csv','chains.csv')}))

if __name__=='__main__':inventory()
