"""Independent checks of the published city measurements, after model selection.

Reads CSV matches and model digests, never sends a vote to the game. A fresh
implementation derives count cells, event errors and advisories from logs.
"""
from bisect import bisect_left
from collections import Counter,defaultdict
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import mean
from freeze import LOCK,verify_locked,approved
from tracking import Settings
from records import check,digest,rows
from labels import WORK

HERE=Path(__file__).resolve().parent
DEVELOPMENT={'nano-v2':'nano','lens01-wide':'lens01','units02-wide':'units02','units16-wide':'units16',
             'units02-road':'units02','units02-dev-npu':'units02'}


def read(path):return json.loads(path.read_text(encoding='utf8'))


def near(x,y):
    return (x is y) if x is None or y is None else math.isclose(float(x),float(y),abs_tol=1e-8,rel_tol=1e-7)


def require(a,b,msg):
    if not near(a,b):raise ValueError(f'{msg} {a!r} vs {b!r}')


def divide(a,b):return a/b if b else None


def ratio(values,k):return divide(sum(bool(r['matched']) for r in values if r[k]=='True'),sum(r[k]=='True' for r in values))


def advice(f,b,c):
    if c<.88 or abs(f-b)<2 or max(f,b)<3 or abs(f-b)<.22*(f+b):return 0
    return 1 if f>b else -1


def validate(folder,tag,kind,expected,keys,truth):
    head=folder/'metrics.json'
    info=read(head)
    check(info['tag']==tag and set(info['sequences'])==set(keys),'missing sequence')
    check(info['protocol']==dict(lateral_gate=2.25,time_gate=12.,period=256),'changed numerical tolerance')
    inp=WORK/'predictions'/info['prediction']
    jobs=read(inp/'run.json')
    check(info['outputs']==digest(inp/'run.json') and jobs['model']==expected['weights'],'wrong cache')
    for name,h in info['files'].items():check(digest(folder/name)==h,'changed data '+name)
    if kind=='test':approved(info['prediction'],Settings(**info['parameters']),tag,info['survey'])
    else:check(info['parameters']==expected['settings'],'changed thresholds')
    check(info['split']==kind and [p['key'] for p in jobs['captures']]==keys,'order')
    feeds={}
    for p in jobs['captures']:
        k=p['key'];summary=WORK/'corpus/score'/k/'summary.json'
        mount=WORK/'corpus/camera'/k/'mount.csv'
        check(digest(summary)==info['sequences'][k]['ref'] and read(summary)['sha_rgb']==p['sha_rgb'] and
              p['output']==digest(inp/(k+'.npz')) and p['sha_mount']==digest(mount),'prediction data')
        feeds[k]=[float(u['time']) for u in rows(mount)]
    gt=list(rows(folder/'reference.csv'))
    pred=list(rows(folder/'estimates.csv'))
    labels={}
    timed=Counter()
    for source,series in (('',gt),('est_',pred)):
        group={(v['key'],v['id']):v for v in series}
        check(len(group)==len(series),'event index')
        labels[source]=group
        for r in series:
            k=r['key'];d=int(r['sign'])
            check(d in (1,-1) and float(r['stop'])>=float(r['start']),'invalid passage')
            if source:
                at=float(r['released'])
                check(at>=float(r['stop'])-1e-5 and at in feeds[k],'late release or non-image clock')
            else:
                at=feeds[k][min(len(feeds[k])-1,bisect_left(feeds[k],float(r['stop'])))]
            timed[k,d,source,max(0,math.ceil(at/256)-1)]+=1
    tripset=[{k:v for k,v in r.items() if k!='matched'} for r in gt]
    check(truth.setdefault('events',tripset)==tripset,'different event targets')
    for source,other in (('','est_'),('est_','')):
        for (k,i),r in labels[source].items():
            j=r['matched']
            if j=='':continue
            y=labels[other][k,j]
            check(y['matched']==i and r['sign']==y['sign'],'inconsistent pairing')
            check(abs(float(r['stop'])-float(y['stop']))<=12 and abs(float(r['x'])-float(y['x']))<=2.25,'match tolerance')
    windows=list(rows(folder/'intervals.csv'))
    ident={(r['key'],int(r['sign']),int(r['interval'])):r for r in windows}
    check(len(windows)==len(ident)==2*sum(int(v[-1]//256) for v in feeds.values()),'complete intervals')
    targets=[{k:v for k,v in r.items() if not k.startswith('est_')} for r in windows]
    check(truth.setdefault('windows',targets)==targets,'different evaluation windows')
    for (k,d,i),r in ident.items():
        check((k,-d,i) in ident and int(r['end'])==256*(i+1) and int(r['end'])<=feeds[k][-1],'missing sign')
        for source in ('','est_'):
            check(timed[k,d,source,i]==int(r[source+'volume']),'causal count cell')
            for which in (1,-1):
                item=ident[k,which,i]
                require(float(item[source+'volume'])+.75*float(item[source+'stock'])+1.75*float(item[source+'queue']),
                        item[source+'pressure'],'pressure')
            prompt=advice(float(ident[k,1,i][source+'pressure']),float(ident[k,-1,i][source+'pressure']),float(r['coverage']))
            check(prompt==int(r[source+'vote']),'advisory')
    matched=[r for r in gt if r['matched']]
    true_n=len(gt);got=len(pred);hits=len(matched)
    votes=[r for r in windows if int(r['sign'])==1]
    active=[r for r in votes if int(r['vote'])]
    def vote_ok(rr):return divide(sum(u['vote']==u['est_vote'] for u in rr),len(rr))
    def error(f):
        return sum(abs(float(v[f])-float(v['est_'+f])) for v in windows)
    def deviation(field):
        return sum(abs(float(r[field])-float(labels['est_'][r['key'],r['matched']][field])) for r in matched)
    vol=sum(int(x['volume']) for x in windows)
    actual=dict(frames=sum(map(len,feeds.values())),true=true_n,predicted=got,matched=hits,false=got-hits,missed=true_n-hits,
          precision=divide(hits,got),recall=divide(hits,true_n),f1=divide(2*hits,got+true_n),volume_wape=divide(error('volume'),vol),
          stock_mae=divide(error('stock'),len(windows)),queue_mae=divide(error('queue'),len(windows)),
          speed_mae=divide(deviation('speed'),hits),time_mae=divide(deviation('stop'),hits),lateral_mae=divide(deviation('x'),hits),
          actions=len(active),action_agreement=vote_ok(active),decision_agreement=vote_ok(votes),
          spurious_actions=sum(not int(x['vote']) and int(x['est_vote'])!=0 for x in votes),
          wrong_side=sum(int(x['vote'])*int(x['est_vote'])<0 for x in votes),occluded_recall=ratio(gt,'occluded'),
          large_recall=ratio(gt,'large'),freight_recall=ratio(gt,'articulated'),decisions=len(votes),direction_windows=len(windows))
    result=info['combined']['all']['summary']
    for k,v in actual.items():require(v,result[k],tag+' '+k)
    check(info['total_ms']['samples']==actual['frames'],'unmeasured time')
    print(tag,true_n,got,hits,round(actual['f1'],4),round(actual['volume_wape'],4),flush=True)
    return dict(sha256=digest(head),cache=digest(inp/'run.json'),totals=actual,verification_fields=len(actual))


def review(final=False):
    lock=verify_locked()
    reports={}
    for split,tests in [('dev',DEVELOPMENT),('test',{k:r['model'] for k,r in lock['evaluations'].items()})]:
        if split=='test' and not final:break
        keys=lock['keys'] if split=='test' else ['garden%02d'%n for n in range(1,6)]
        targets={}
        for tag,model in tests.items():
            reports[tag]=validate(WORK/'evaluation'/tag,tag,split,lock['candidates'][model],keys,targets)
    return dict(lock=digest(LOCK),checks=reports,script=digest(Path(__file__)))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--all',action='store_true')
    p.add_argument('--save',type=Path)
    args=p.parse_args()
    result=review(args.all)
    if args.save:
        if args.save.exists():check(read(args.save)==result,'previous review differs')
        else:
            args.save.parent.mkdir(parents=True,exist_ok=True)
            with args.save.open('x',encoding='ascii',newline='\n') as f:
                json.dump(result,f,sort_keys=True,indent=2,allow_nan=False);f.write('\n')
