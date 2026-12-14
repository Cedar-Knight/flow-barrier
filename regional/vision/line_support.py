"""Post-test diagnostic of visibility near the stored gates, for evaluation only.

For every physical passage recover the two lead-vehicle exposures bracketing
each line. Read the engine visibility passes. Never alter a reference, match,
detector output or eligibility rule. Reproducible without a game or NumPy.
"""
from __future__ import annotations
import argparse
from bisect import bisect_left
from collections import defaultdict
import csv
import gzip
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]/'build/regional/vision'
STORE=HERE/'evidence'
SCORES=(('dev','units02-wide'),('test','units02-holdout'))


def check(ok,reason):
    if not ok:raise ValueError(reason)


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def digest(path):return sha256(path.read_bytes()).hexdigest()


def rows(path):
    handle=gzip.open if path.suffix=='.gz' else open
    with handle(path,'rt',encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)


def events(split,tag,release):
    root=BASE/'evaluation'/tag
    check(digest(root/'metrics.json')==release['checks'][tag]['sha256'],'different metrics')
    info=read(root/'metrics.json')
    check(info['split']==split,'split')
    items=defaultdict(list)
    for r in rows(root/'reference.csv'):
        items[r['key']].append(r)
    check(sum(map(len,items.values()))==info['combined']['all']['summary']['true'],'missing passages')
    for key,rr in sorted(items.items()):
        score=BASE/'corpus/score'/key
        raw=BASE/'corpus/camera'/key
        source=score/'bodies.csv.gz'
        verify=read(score/'summary.json')
        check(digest(source)==verify['files'][source.name],'visibility evidence changed')
        t=[float(r['time']) for r in rows(raw/'mount.csv')]
        check(len(t)==verify['frames'] and all(a<b for a,b in zip(t,t[1:])),key+' times')
        needed=set()
        for r in rr:
            for attr in ('start','stop'):
                i=bisect_left(t,float(r[attr]))
                check(1<=i<len(t),key+' missing bracket')
                needed.update(((r['token'],i-1),(r['token'],i)))
        bodies={}
        for q in rows(source):
            k=q['track'],int(q['frame'])
            if k in needed and q['role']=='0':
                check(k not in bodies,'lead duplicate')
                bodies[k]=q
        check(all(k in bodies for k in needed),'unrecorded event')
        for r in rr:
            d=int(r['sign'])
            props=dict(split=split,key=key,event=r['id'],sign=d,hit=int(bool(r['matched'])),
                       occluded=int(r['occluded']=='True'),large=int(r['large']=='True'))
            for pos,prefix in [(20,'near'),(30,'far')]:
                clock=float(r['start' if (d==1)==(pos==20) else 'stop'])
                i=bisect_left(t,clock)
                pair=[bodies[r['token'],k] for k in (i-1,i)]
                z0,z1=[float(b['z']) for b in pair]
                check(d*(z0-pos)<0<=d*(z1-pos),'line order')
                check(abs(t[i-1]+(pos-z0)*(t[i]-t[i-1])/(z1-z0)-clock)<1e-5,'gate interpolation')
                # Positive differences between the traffic-only and scene mask
                # count pixels lost to scenery. The two passes can disagree at
                # the silhouette edge. We never infer a particular object ID.
                stats={field:sum(int(q[field]) for q in pair)
                       for field in ('keep','pixels','static_lost','clipped')}
                stats['empty']=int(stats['pixels']==0)
                stats['unusable']=int(not stats['keep'])
                stats['frame']=i
                props.update({prefix+'_'+field:value for field,value in stats.items()})
            yield props


def aggregate(items):
    def count(field):return sum(r[field] for r in items)
    out=dict(events=len(items),matched=count('hit'),occluded=count('occluded'),
             both_supported=sum(bool(q['near_keep'] and q['far_keep']) for q in items))
    for key in ('near','far'):
        seen=count(key+'_pixels')
        lost=count(key+'_static_lost')
        out[key]=dict(unusable=count(key+'_unusable'),zero_pixels=count(key+'_empty'),
                      bracketing_labels=count(key+'_keep'),seen_pixels=seen,static_lost=lost,
                      scene_loss=lost/(seen+lost) if lost+seen else None,clipped=count(key+'_clipped'))
    return out


def make():
    audit=read(STORE/'audit.json')
    entries=[q for split,tag in SCORES for q in events(split,tag,audit)]
    out=StringIO()
    writer=csv.DictWriter(out,fieldnames=list(entries[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(entries)
    csvbuf=out.getvalue().encode('ascii')
    report=dict(method='Lead vehicle, two recorded positions bracketing each fixed line. Descriptive only.',
                script=digest(Path(__file__)),audit=digest(STORE/'audit.json'),data=sha256(csvbuf).hexdigest())
    for group in ('split','key'):
        report[group]={k:aggregate([q for q in entries if q[group]==k]) for k in sorted({r[group] for r in entries})}
    return {'line_visibility.csv':csvbuf,
            'line_visibility.json':(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+'\n').encode('ascii')}


def run(write=False):
    artifacts=make()
    for filename,content in artifacts.items():
        p=STORE/filename
        if write and not p.exists():
            with p.open('xb') as f:f.write(content)
        check(p.read_bytes()==content,'visibility report drift '+filename)
    report=json.loads(artifacts['line_visibility.json'])
    print('clip events hits supported-both near-unusable far-unusable near-scene-loss far-scene-loss')
    for k,r in report['key'].items():
        print(k,r['events'],r['matched'],r['both_supported'],r['near']['unusable'],r['far']['unusable'],
              '%.2f%% %.2f%%'%(100*r['near']['scene_loss'],100*r['far']['scene_loss']))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true',help='Create the diagnostic tables only if absent')
    run(ap.parse_args().write)
