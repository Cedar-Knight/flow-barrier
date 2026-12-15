"""Repeat assignment and errors without NumPy, the detector or the game."""
from collections import Counter,defaultdict
from pathlib import Path
from depth_ledger import align,box,check,digest,overlap,rows,value

def grouped(records):
    result=defaultdict(list)
    for r in records:
        result[int(r['site']),int(r['index'])].append(r)
    return result

def verify(folder):
    proof=value(folder/'instant.json')
    master=value(folder/'summary.json')
    check(proof['run']==folder.name and proof['source']==master['features'] and
          proof['rule']==digest(Path(__file__).resolve().parents[1]/'optics/instant.py') and
          proof['replay_max_error']==master['live_replay_max_error'],'Incorrect image replay')
    raw=grouped(rows(folder/'raw_boxes.csv'))
    actual=grouped(rows(folder/'instant_boxes.csv'))
    original=grouped(rows(folder/'occupancy.csv'))
    road=grouped(rows(folder/'road.csv'))
    bodies=defaultdict(list)
    for site in range(5):
        for x in rows(folder/('truth-'+str(site))/'bodies.csv.gz'):
            bodies[site,1+6*int(x['frame'])].append(x)
    notes=Counter()
    totals=Counter()
    for f,r in zip(rows(folder/'frames.csv'),rows(folder/'instant_counts.csv'),strict=True):
        key=int(f['site']),int(f['index'])
        check((r['site'],r['index'],r['frame'])==(f['site'],f['index'],f['frame']),'Inventory clock')
        all_boxes=raw.pop(key,[])
        previous=original.pop(key,[])
        calls=actual.pop(key,[])
        ground=road.pop(key,[])
        scene=bodies.pop(key,[])
        visible={b['slot']:b for b in scene if b['keep']=='1'}
        check([int(b['key']) for b in all_boxes]==list(range(int(f['proposals']))) and
              all(b['frame']==r['frame'] for b in all_boxes+calls),'Candidate order')
        for car in ground:
            if car['found']=='0' and car['keep']=='1':
                notes['miss_visible']+=1
                notes['with_proposal']+=int(any(overlap(visible[car['slot']],b)>=.5 for b in all_boxes))
        check(len(calls)>=len(previous) and len({b['key'] for b in calls})==len(calls),'Lost or duplicated inventory')
        for i,c in enumerate(calls):
            k=int(c['key'])
            check(0<=k<len(all_boxes) and box(c)==box(all_boxes[k]) and int(c['added'])==int(i>=len(previous)),
                  'Inventory box substitution')
            if i<len(previous):
                check(box(previous[i])==box(c) and c['side']==previous[i]['side'],'Changed tracked box')
            else:
                check(r['usable']=='1','Added from invalid image')
            notes['extra_'+c['reason']]+=int(c['added'])
        matched=align(scene,[dict(c,item=i) for i,c in enumerate(calls)])
        correct=sum(1 for v in matched.values() if v=='road')
        delta=len(calls)-len(ground)
        additional=len(calls)-len(previous)
        check(tuple(int(r[k]) for k in ('ground','baseline','added','correct','delta'))==
              (len(ground),len(previous),additional,correct,delta),'Frame totals')
        totals.update(frames=1,extra=additional,correct=correct,total=len(calls),exact=int(delta==0),
            nonempty_exact=int(bool(ground) and delta==0),empty_overcount=int(not ground and delta>0),
            under=max(0,-delta),over=max(0,delta))
    check(not any((raw,actual,original,road,bodies)) and totals['frames']==master['frames'] and
          all(proof[k]==v for k,v in totals.items()) and dict(notes)==proof['detail'] and
          round((totals['under']+totals['over'])/totals['frames'],6)==proof['mae'],'Inventory totals')
    print(folder.name,'inventory additions',totals['extra'],'undercount / overcount',totals['under'],totals['over'])

if __name__=='__main__':
    import sys
    verify(Path(__file__).resolve().parents[1]/'evidence/depth'/sys.argv[1])
