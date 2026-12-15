"""Post-pilot siting audit. Keep the original shortlist and its counterexamples."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import math
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from audit import RUNS,EVID,check,rows,to_json,digest,read_vehicles,write_csv

EMERGENCY={'Ambulance','Police Car','Fire Truck'}
SERVICES={'HospitalAI','PoliceStationAI','FireStationAI','DisasterResponseBuildingAI'}

def distance(start,finish,point):
    ax,az=map(float,[start['x'],start['z']])
    dx,dz=float(finish['x'])-ax,float(finish['z'])-az
    length=math.hypot(dx,dz)
    vx,vz=float(point['x'])-ax,float(point['z'])-az
    return (vx*dx+vz*dz)/length,(vx*dz-vz*dx)/length,length

def base_counts(path,road):
    cars=read_vehicles(path)
    lanes={(int(l['segment']),int(l['slot'])):(int(l['a']),int(l['b'])) for l in rows(path/'lanes.csv')}
    who={int(r['id']):r['name'] for r in rows(path/'fleet.csv')}
    life={int(r['identity']):r for r in rows(path/'life.csv') if r['kind']=='enter'}
    terminal={int(r['identity']):r for r in rows(path/'terminals.csv')}
    out=[]
    for j,x in enumerate(road):
        ss=list(map(int,x['segments'].split()))
        use=cars[np.isin(cars['segment'],ss)]
        idx=defaultdict(list)
        for row in use:
            if (int(row['segment']),int(row['slot'])) in lanes:idx[int(row['identity'])].append(row)
        sp=Counter()
        for i,h in idx.items():
            special=who[int(life[i]['model'])] in EMERGENCY
            sp['service']+=int(special)
            born=int(life[i]['tick'])
            lost=terminal[i]
            enter=born>0 and int(h[0]['t'])-born<8
            leave=lost['status']!='present' and int(lost['last_tick'])-int(h[-1]['t'])<8
            turns=False
            for a,b in zip(h,h[1:]):
                if int(b['t'])-int(a['t'])!=8 or b['segment']!=a['segment']:continue
                pos=lambda r:lanes[int(r['segment']),int(r['slot'])]
                if pos(a)==pos(b)[::-1]:turns=True;break
            sp['born']+=int(enter)
            sp['left']+=int(leave)
            sp['flip']+=int(turns)
            sp['access']+=int(enter or leave or turns)
        out.append(dict(run=path.name,site=j,segments=x['segments'],lifetimes=len(idx),emergency=sp['service'],
                        began_on_link=sp['born'],ended_on_link=sp['left'],slot_direction_changed=sp['flip'],
                        any_access_proxy=sp['access']))
    return out

def record(path,out):
    bldg=list(rows(path/'buildings.csv'))
    log=(path/'survey.log').read_text(encoding='utf8')
    check(bldg and f'Stock building access records={len(bldg)}' in log,'Incomplete building snapshot')
    nodes={int(r['node']):r for r in rows(path/'nodes.csv')}
    cross=[x for x in rows(HERE/'streets.csv') if x['screen']=='test']
    incidents=[];candidate=[]
    baselines=[]
    for name in ('quietB','quietC'):
        baselines+=base_counts(RUNS/name,cross)
    for j,c in enumerate(cross):
        nn=[int(k) for k in c['nodes'].split()]
        ss={int(k) for k in c['segments'].split()}
        a,b=nodes[nn[0]],nodes[nn[-1]]
        active=0; project={};declared=set();closest=set()
        for q in bldg:
            k=int(q['building'])
            m,y,length=distance(a,b,q)
            foot=-8<=m<=length+8 and abs(y)<=52
            linked=int(q['access']) in ss
            found=int(q.get('road',0)) in ss
            if linked:declared.add(k)
            if found:closest.add(k)
            if not (foot or linked or found):continue
            if q['ai'] in SERVICES:
                project[k]=q['ai']
                incidents.append(dict(site=j,building=k,ai=q['ai'],station_m=round(m,2),lateral_m=round(y,2),
                        cached_access=q['access'],queried_road=q.get('road',''),near=int(foot),road_match=int(found)))
            if foot:active+=1
        ref=[v for v in baselines if v['site']==j]
        candidate.append(dict(site=j,segments=c['segments'],length=c['length'],entries=c['nodes'],
           near_buildings=active,direct_cached=len(declared),queried_matches=len(closest) if 'road' in bldg[0] else None,
           near_emergency=len(project),review='exclude' if project else 'review',
           aa_lifetimes=sum(s['lifetimes'] for s in ref),aa_emergency=sum(s['emergency'] for s in ref),
           aa_access_proxy=sum(s['any_access_proxy'] for s in ref)))
    for name,items in [('services',incidents),('candidates',candidate),('baseline',baselines)]:
        if items:write_csv(out/(name+'.csv'),list(items[0]),[list(r.values()) for r in items])
    to_json(out/'buildings.json',dict(run=path.name,records=len(bldg),file=digest(path/'buildings.csv'),
        missing_access=sum(q['access']=='0' for q in bldg),using_road_query='road' in bldg[0],
        lookup='FindPathPosition' if 'entry_x' in bldg[0] else 'FindSegment' if 'road' in bldg[0] else 'none',
        linked_by_query=sum(int(q.get('road',0))>0 for q in bldg),buffer_m=52,
        end_margin_m=8,axis='line between outer node centres',event_proxy='first or last lifetime sample, or adjacent opposite slots on one segment'))
    for c in candidate:print(c['site'],c['near_emergency'],c['aa_lifetimes'],c['aa_emergency'],c['aa_access_proxy'])
    return candidate

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source')
    a=p.parse_args()
    check(a.source.isalnum(),'Run label')
    record(RUNS/a.source,EVID/'siting'/a.source)
