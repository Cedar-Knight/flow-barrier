"""Validate the archived lane curves, approach space and extreme joint poses."""
from collections import defaultdict
from math import acos, dist, degrees, hypot
from pathlib import Path
from depth_ledger import rows,check,digest,value

def sub(a,b):return tuple(x-y for x,y in zip(a,b,strict=True))
def dot(a,b):return sum(x*y for x,y in zip(a,b,strict=True))
def midpoint(a,b):return tuple(.5*(x+y) for x,y in zip(a,b,strict=True))

def bend(points,q):
    a=sub(points[q],points[q-1])
    b=sub(points[q+1],points[q])
    return degrees(acos(max(-1,min(1,dot(a,b)/(hypot(*a)*hypot(*b))))))

def chord(items):
    # Use just the physical endpoints, not the original cubic interpolation.
    ends=[]
    for side in (0,1):
        control=[]
        for lane in sorted((x for x in items if int(x['donor'])==side),key=lambda x:int(x['link'])):
            a,b=[tuple(float(lane[k+coord]) for coord in 'xyz') for k in 'ps']
            if control:check(dist(control[-1],a)<.01,'Gap between cubics')
            control.extend((a,b))
        ends.append((control[0],control[-1]))
    a,b=[midpoint(*v) for v in zip(*ends,strict=True)]
    dx,_,dz=sub(b,a)
    heading=(dx/hypot(dx,dz),0,dz/hypot(dx,dz))
    along=lambda p:dot(sub(p,a),heading)
    low=max(along(e[0]) for e in ends)
    high=min(along(e[1]) for e in ends)
    return low,high,along

def verify(city):
    e=city/'evidence'
    root=e/'siting/alignment'
    proof=value(root/'audit.json')
    for file,expected in proof['files'].items():
        check(digest(root/file)==expected,'Changed alignment evidence')
    for file in ('alignment.md','streets.csv'):
        check(digest(city/'plan'/file)==proof['sources'][file],'Alignment selection')
    for file in ('potential.csv','profiles.csv'):
        check(digest(e/'siting/layouts'/file)==proof['sources'][file],'Length screen changed')
    baselines=[int(q['links']) for q in rows(e/'siting/layouts/profiles.csv') if q['passes']=='1']
    plan=[q['segments'].split() for q in rows(city/'plan/streets.csv') if q['screen']=='test']
    groups=defaultdict(list)
    for row in rows(root/'points.csv'):groups[int(row['site']),int(row['direction'])].append(row)
    key=lambda q:(int(q['site']),int(q['direction']),int(q['links']))
    coords=defaultdict(lambda:defaultdict(list))
    for q in rows(root/'exposures.csv'):
        chain=coords[key(q)][int(q['pose'])]
        check(len(chain)==int(q['joint']),'Missing link')
        chain.append(tuple(float(q[k]) for k in 'xyz'))
    cases=set();fitted=0
    for row in rows(root/'summary.csv'):
        i,d,n=key(row)
        check((i,d,n) not in cases and d in (-1,1),'Unexpected direction profile')
        cases.add((i,d,n))
        pieces=groups[i,d]
        segments=plan[i][::d]
        check(segments==row['segments'].split() and len(pieces)==2*len(segments) and
              all(r['segment']==segments[int(r['link'])] for r in pieces),'Different chain')
        low,high,along=chord(pieces)
        check(abs(high-low-float(row['overlap_m']))<1e-5,'Projected length')
        best=max((k for k in baselines if k<=int(row['nominal_links']) and k*2+56<=high-low+.02),default=0)
        check(n==best or i==0 and n==best-2,'Unexpected follow-up')
        if not n:continue
        fitted+=1
        samples=coords.pop((i,d,n))
        t,q,u,j=[int(row[k]) for k in ('angular_pose','angular_joint','step_from','step_joint')]
        check(set(samples)=={0,104,208,312,416,t,u,u+1},'Missing peak or reference pose')
        for k,chain in samples.items():
            check(len(chain)==n+1 and all(abs(dist(a,b)-2)<.000001 for a,b in zip(chain,chain[1:])),
                  'Incorrect element length')
            check(max(bend(chain,q) for q in range(1,n))<=float(row['peak_deg'])+.000002,'Excess articulation')
            check(min(along(chain[0])-low,high-along(chain[-1]))>=float(row['apron_m'])-1e-6,'Lost approach')
        angle=bend(samples[t],q)
        movement=dist(samples[u][j],samples[u+1][j])
        check(abs(angle-float(row['peak_deg']))<.000002 and abs(movement-float(row['max_step_m']))<.0000001 and
              int(angle<10 and movement<.09)==int(row['kinematics']),'Peak witness')
        check(all(abs(dist(a,b)-6)<.000001 for a,b in zip(samples[0],samples[416])),'Incomplete shift')
    check(not coords and len(cases)==10 and len(groups)==8 and fitted==8,'Incomplete site audit')
    reference=proof['reference']
    check(reference['joints']==417*137 and reference['sha256']==value(e/'street/line05/rail.json')['files']['pins.csv'],
          'Changed benchmark')
    print(f"Alignment       {len(groups)} directed roads   {fitted} configurations with archived extreme poses")

if __name__=='__main__':verify(Path(__file__).resolve().parents[1])
