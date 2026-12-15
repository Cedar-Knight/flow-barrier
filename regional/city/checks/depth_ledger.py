"""Recompute camera/body matches from compact screen-space evidence."""
from collections import defaultdict
import csv
import gzip
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

def check(ok,why):
    if not ok:raise ValueError(why)

def rows(p):
    with (gzip.open(p,'rt',newline='',encoding='utf-8-sig') if p.suffix=='.gz'
          else p.open(newline='',encoding='utf-8-sig')) as handle:
        yield from csv.DictReader(handle)

def digest(p):return sha256(p.read_bytes()).hexdigest()

def value(p):return json.loads(p.read_text(encoding='utf8'))

def category(r):
    if int(r['role'])==1:return 'trailer'
    if int(r['role'])==2:return 'parked'
    check(r['role']=='0','Unknown body role')
    if 14<=float(r['z'])<40 and abs(float(r['x']))<=9 and abs(float(r['y']))<3 and abs(float(r['fz']))>.75:return 'road'
    return 'outside'

def box(item):
    x,y,a,b=[float(item[k]) for k in ('x0','y0','x1','y1')]
    check(all(isfinite(k) for k in (x,y,a,b)) and x<a and y<b,'Invalid rectangle')
    return x,y,a,b

def overlap(a,b):
    x,y,X,Y=box(a)
    i,j,I,J=box(b)
    cross=max(0,min(X,I)-max(x,i))*max(0,min(Y,J)-max(y,j))
    return cross/((X-x)*(Y-y)+(I-i)*(J-j)-cross)

def cardinality(edges):
    # Small bipartite graph. Each visit may reassign an earlier claim to
    # keep both observations. This calculation is independent of SciPy.
    taken={}
    def visit(k,seen):
        for slot in edges[k]:
            if slot in seen:continue
            seen.add(slot)
            if slot not in taken or visit(taken[slot],seen):
                taken[slot]=k
                return True
        return False
    for i in range(len(edges)):visit(i,set())
    return len(taken)

def align(bodies,results):
    kept={int(r['slot']):r for r in bodies if r['keep']=='1'}
    matches={}
    graph=[]
    for j,r in enumerate(results):
        check(int(r['item'])==j and int(r['side']) in (1,-1),'Observation order')
        candidates={s:overlap(r,b) for s,b in kept.items()}
        edges=[s for s,w in candidates.items() if w>=.5]
        graph.append(edges)
        if not r['slot']:
            check(r['reason']=='unmatched' and not r['iou'],'Invalid unmatched box')
            continue
        slot=int(r['slot'])
        check(slot in edges and slot not in matches and abs(candidates[slot]-float(r['iou']))<=.0000051,'Box allocation')
        body=kept[slot]
        label=category(body)
        if label=='road' and int(r['side'])!=(1 if float(body['x'])>0 else -1):label='direction'
        check(label==r['reason'],'Wrong observation group')
        matches[slot]=label
    check(cardinality(graph)==len(matches),'Some boxes could have been matched')
    return matches

def road_samples(bodies,results,correct):
    ground={int(b['slot']):b for b in bodies if category(b)=='road'}
    check(len(ground)==len(results)==len({r['slot'] for r in results}),'Road sample count')
    for r in results:
        key=int(r['slot'])
        b=ground[key]
        keep=int(b['keep'])
        check(keep==int(b['reason']=='visible') and all(r[k]==b[k] for k in ('track','keep','reason','visibility')),
              'Changed label')
        check(int(r['sign'])==(1 if float(b['x'])>0 else -1),'True side')
        kind='clear' if b['clipped']==b['occluded']=='0' else 'obscured'
        if not keep:kind='excluded' if int(b['pixels']) else 'hidden'
        check(r['group']==kind and int(r['found'])==int(correct.get(key)=='road') and
              int(r['wrong'])==int(correct.get(key)=='direction'),'Unlinked ground result')
        if keep:
            lum=float(r['luma'])
            check(0<=lum<=255 and r['brightness']==('dark' if lum<90 else 'light'),'Brightness group')
        else:check(not r['luma'] and r['brightness']=='unscored','Invisible brightness assignment')

def verify(folder):
    root=value(folder/'summary.json')
    for k,h in root['files'].items():check(digest(folder/k)==h,'Diagnostic file '+k)
    check(folder.name==root['run'] and root['live_replay_max_error']<.01 and
          [r['site'] for r in root['cameras']]==list(range(5)),'Camera set')
    frames=list(rows(folder/'frames.csv'))
    examples=list(rows(folder/'examples.csv'))
    check(len(examples)==10 and {(int(x['slot']),int(x['frame'])) for x in examples}==
          {(site,i) for site in range(5) for i in (1,19)},'Depth frame coverage')
    for x in examples:
        check(x['run']==folder.name and x['block']=='1' and any(r['site']==x['slot'] and r['index']==x['frame']
              and r['tick']==x['time'] for r in frames),'Image clock')
        if x['frame']=='19':
            check(digest(folder/('lens-'+x['slot']+'.png'))==x['png'],'Image changed')
    persons=list(rows(folder/'road.csv'))
    readings=list(rows(folder/'occupancy.csv'))
    def index(data):
        result=defaultdict(list)
        for r in data:
            check(r['run']==folder.name and int(r['index'])==1+6*int(r['frame']),'Sample sequence')
            result[int(r['site']),int(r['frame'])].append(r)
        return result
    grid=index(frames)
    truth=index(persons)
    outputs=index(readings)
    check(len(frames)==len(grid)==root['frames'] and len(persons)==root['road'] and len(readings)==root['observations'],
          'Sample totals')
    changed=foreground=parked=totalerr=exact=0
    for camera in root['cameras']:
        site=camera['site']
        base=folder/('truth-'+str(site))
        info=value(base/'summary.json')
        for k,h in info['files'].items():check(digest(base/k)==h,'Diagnostic view '+k)
        for k,h in info['source'].items():
            check(sha256(gzip.decompress((base/(k+'.gz')).read_bytes())).hexdigest()==h,'Original pose hash')
        check(digest(base/'bodies.csv.gz')==camera['labels'] and digest(base/'join.csv')==camera['join'] and
              camera['rgb']==info['sha_rgb'],'View binding')
        labels=defaultdict(list)
        for r in rows(base/'bodies.csv.gz'):labels[int(r['frame'])].append(r)
        view=list(rows(base/'join.csv'))
        timeline=list(rows(base/'frames.csv.gz'))
        check(camera['frames']==len(view)==len(timeline)==info['frames'],'Image count')
        proof=list(rows(base/'proof.csv'))
        count=sum(int(q['pixels']) for q in proof)
        supporting=sum(int(q['changed']) for q in proof)
        check(0<=supporting==info['supported']==camera['changed']<=count==info['examined']==camera['foreground'],'Image support')
        changed+=supporting
        foreground+=count
        for j,event in enumerate(view):
            key=site,j
            frame,=grid.pop(key)
            check(int(event['frame'])==int(timeline[j]['frame'])==j and event['unity']==timeline[j]['unity'] and
                  int(event['site'])==site and event['index']==frame['index'] and event['t']==frame['tick'],'Observation clock')
            actors=labels.pop(j,[])
            cars=truth.pop(key,[])
            seen=outputs.pop(key,[])
            check(len(actors)==int(timeline[j]['draws']) and [int(b['slot']) for b in actors]==list(range(1,len(actors)+1)),
                  'Incomplete labels')
            matches=align(actors,seen)
            road_samples(actors,cars,matches)
            p=sum(r['role']=='2' and r['keep']=='1' for r in actors)
            delta=len(seen)-len(cars)
            expected=(len(cars),sum(int(r['keep']) for r in cars),len(seen),sum(int(r['found']) for r in cars),p,
                      sum(d=='parked' for d in matches.values()),delta)
            check(expected==tuple(int(frame[k]) for k in ('ground','usable','observations','matches','parked_targets',
                  'parked_matches','stock_delta')),'Frame result')
            parked+=p
            totalerr+=abs(delta)
            exact+=delta==0
        check(not labels,'Unmatched labels')
    check(not outputs and not truth and not grid,'Unmatched observations')
    check(parked==root['parked_targets'] and exact==root['exact_count'] and abs(totalerr/len(frames)-root['stock_mae'])<=.00000051 and
          abs(changed/foreground-root['changed_under_mask'])<=.00000051,'Diagnostic totals')
    rates={r['group']:r for r in rows(folder/'coverage.csv')}
    check(set(rates)==set('all clear obscured hidden excluded dark light'.split()),'Visibility groups')
    for mode,r in rates.items():
        members=[s for s in persons if mode in ('all',s['group'],s['brightness'])]
        good=sum(int(s['found']) for s in members)
        check(good==int(r['correct']) and len(members)==int(r['support']),'Coverage counts')
        if members:check(abs(good*100/len(members)-float(r['pct']))<=.00051,'Coverage ratio')
        else:check(not r['pct'],'Empty group percentage')
    types={r['reason']:r for r in rows(folder/'attribution.csv')}
    check(set(types)==set('road direction outside trailer parked unmatched'.split()),'Occupancy groups')
    for reason,r in types.items():
        items=[x for x in readings if x['reason']==reason]
        check((len(items),sum(int(x['stopped']) for x in items),sum(int(x['extra']) for x in items))==
              tuple(int(r[k]) for k in ('observations','stopped','persistent_only')),'Attribution totals')
    print(f"Depth audit   {len(frames)} images   {len(persons)} road bodies   {len(readings)} occupancy estimates")

if __name__=='__main__':
    import sys
    verify(Path(__file__).resolve().parents[1]/'evidence/depth'/sys.argv[1])
