"""Frozen proposals in, occupancy comparison out. Open the labels after replay."""
from collections import defaultdict,Counter
from pathlib import Path
import argparse
import csv
import gzip
import json
from depth_review import estimates
from metrics import RUNS,EVID,check,rows,save,to_json,digest
from depth_match import pair,role
from instant import inventory

CORNER=('x0','y0','x1','y1')
def measure(run,stage):
    check(run.isalnum(),'Unknown experiment')
    source=RUNS/run
    out=EVID/'depth'/run
    observed,error=estimates(source,stage,inventory)
    meta=json.loads((out/'summary.json').read_text())
    check(error==meta['live_replay_max_error'] and digest(source/'features.bin')==meta['features'],'Not the same sensor stream')
    old=defaultdict(list)
    for row in rows(out/'occupancy.csv'):old[int(row['site']),int(row['index'])].append(row)
    targets=defaultdict(list)
    for row in rows(out/'road.csv'):targets[int(row['site']),int(row['index'])].append(row)
    bodies=defaultdict(list)
    for camera in meta['cameras']:
        site=camera['site']
        path=out/('truth-'+str(site))/'bodies.csv.gz'
        check(digest(path)==camera['labels'],'Changed labels')
        with gzip.open(path,'rt',encoding='utf-8',newline='') as f:
            for row in csv.DictReader(f):bodies[site,int(row['frame'])].append(row)
    results=[];boxes=[];proposals=[];stats=Counter()
    for f in rows(out/'frames.csv'):
        site,index,j=map(int,(f['site'],f['index'],f['frame']))
        stamp=dict(site=site,index=index,frame=j)
        sample=observed.pop((site,index))
        item=sample['inventory']
        b=item['raw']
        checks=old.pop((site,index),[])
        labels=bodies.pop((site,j),[])
        ground=targets.pop((site,index),[])
        check(len(b)==int(f['proposals']) and len(checks)==len(item['confirmed']) and
              len(ground)==int(f['ground']),'Wrong inventory')
        for oldbox,(k,side) in zip(checks,item['confirmed'],strict=True):
            check(side==int(oldbox['side']) and all(float(a)==float(oldbox[t]) for a,t in zip(b[k],CORNER)),
                  'Prior decision changed')
        for k,bb in enumerate(b):proposals.append(dict(**stamp,key=k,**dict(zip(CORNER,map(float,bb)))))
        visible=[r for r in labels if int(r['keep'])]
        for r in ground:
            if int(r['keep']) and not int(r['found']):
                v,=[x for x in visible if x['slot']==r['slot']]
                stats['miss_visible']+=1
                stats['with_proposal']+=int(bool(pair([[float(v[k]) for k in CORNER]],b)))
        calls=item['confirmed']+item['extra']
        check(len({x for x,_ in calls})==len(calls),'Duplicate proposal')
        match=pair([b[k] for k,side in calls],[[float(v[k]) for k in CORNER] for v in visible])
        correct=0
        for i,(k,side) in enumerate(calls):
            slot=iou=None;reason='unmatched'
            if i in match:
                pos,val=match[i]
                v=visible[pos]
                slot=int(v['slot']);iou=round(val,5);reason=role(v)
                if reason=='road' and side!=(1 if float(v['x'])>0 else -1):reason='direction'
            added=int(i>=len(checks))
            stats['extra_'+reason]+=added
            correct+=int(reason=='road')
            boxes.append(dict(**stamp,key=k,side=side,added=added,slot=slot,iou=iou,reason=reason,**dict(zip(CORNER,map(float,b[k])))))
        results.append(dict(**stamp,usable=item['usable'],ground=len(ground),baseline=len(checks),
                            added=len(item['extra']),correct=correct,delta=len(calls)-len(ground)))
    check(not old and not observed and not bodies and not targets,'Unmatched samples')
    for name,data in [('raw_boxes.csv',proposals),('instant_boxes.csv',boxes),('instant_counts.csv',results)]:
        save(out,name,data)
    report=dict(run=run,frames=len(results),extra=sum(r['added'] for r in results),
                total=len(boxes),correct=sum(r['correct'] for r in results),
                exact=sum(r['delta']==0 for r in results),
                nonempty_exact=sum(r['delta']==0 and r['ground']>0 for r in results),
                empty_overcount=sum(r['delta']>0 and r['ground']==0 for r in results),
                under=sum(max(0,-r['delta']) for r in results),over=sum(max(0,r['delta']) for r in results),
                mae=round(sum(abs(r['delta']) for r in results)/len(results),6),
                detail=dict(stats),rule=digest(Path(__file__).with_name('instant.py')),
                source=meta['features'],replay_max_error=error)
    to_json(out/'instant.json',report)
    print(run,report['extra'],report['detail'],report['under'],report['over'],report['correct'],report['exact'],report['mae'])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run')
    p.add_argument('--stage',type=Path,default=RUNS.parent/'optics/camera')
    a=p.parse_args()
    measure(a.run,a.stage)
