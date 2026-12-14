"""Independent standard-library spot checks for the released city tables.

Needs only the evidence tree. No model execution and no interaction with the game.
"""
from __future__ import annotations
from pathlib import Path
import csv
from hashlib import sha256
import json
from math import isclose
import sys
from collections import Counter


HERE=Path(__file__).resolve().parent
DATA=HERE.parents[1]/'build/regional/vision'
RESULT=HERE/'evidence'


def load(p):return json.loads(p.read_text(encoding='utf8'))


def table(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def check(ok,label):
    if not ok:raise ValueError(label)


def checkfile(p,h):
    check(sha256(p.read_bytes()).hexdigest()==h,'changed file '+str(p))


def same(a,b,k):
    check(a==b if None in (a,b) else isclose(float(a),float(b),abs_tol=1e-8),f'{k} {a} vs {b}')


def compare(tag,expected,universe):
    p=DATA/'evaluation'/tag
    checkfile(p/'metrics.json',expected['sha256'])
    head=load(p/'metrics.json')
    for f,h in head['files'].items():checkfile(p/f,h)
    truth=table(p/'reference.csv');seen=table(p/'estimates.csv')
    keys=[{k:v for k,v in r.items() if k!='matched'} for r in truth]
    check(universe.setdefault(head['split'],keys)==keys,'unequal passage target')
    lookup={(r['key'],r['id']):r for r in seen}
    ok=0;errors=0;seconds=0;lateral=0
    paired=set()
    for r in truth:
        if not r['matched']:continue
        name=r['key'],r['matched']
        t=lookup[name]
        check(name not in paired and r['id']==t['matched'] and r['sign']==t['sign'],'overlapping or reversed match')
        paired.add(name)
        time=abs(float(t['stop'])-float(r['stop']))
        x=abs(float(t['x'])-float(r['x']))
        check(time<=12 and x<=2.25 and float(t['released'])+1e-5>=float(t['stop']),'match gate or early reporting')
        errors+=abs(float(t['speed'])-float(r['speed']))
        seconds+=time;lateral+=x;ok+=1
    check(len(seen)==len(lookup) and ok==sum(bool(t['matched']) for t in seen),'passage reuse')
    cells=table(p/'intervals.csv')
    total=sum(int(c['volume']) for c in cells)
    def error(k):
        return sum(abs(float(c[k])-float(c['est_'+k])) for c in cells)
    polls=[c for c in cells if c['sign']=='1']
    required=[c for c in polls if int(c['vote'])]
    def ratio(batch):return sum(c['est_vote']==c['vote'] for c in batch)/len(batch) if batch else None
    def grouped(k,val='True'):
        q=[r for r in truth if r[k]==val]
        return sum(bool(r['matched']) for r in q)/len(q) if q else None
    summary=dict(true=len(truth),predicted=len(seen),false=len(seen)-ok,matched=ok,missed=len(truth)-ok,
        precision=ok/len(seen),recall=ok/len(truth),f1=2*ok/(len(truth)+len(seen)),
        speed_mae=errors/ok,time_mae=seconds/ok,lateral_mae=lateral/ok,
        volume_wape=error('volume')/total,stock_mae=error('stock')/len(cells),queue_mae=error('queue')/len(cells),
        decisions=len(polls),actions=len(required),decision_agreement=ratio(polls),action_agreement=ratio(required),
        occluded_recall=grouped('occluded'),clear_recall=grouped('occluded','False'),
        freight_recall=grouped('articulated'),large_recall=grouped('large'))
    for k,a in summary.items():
        same(a,head['combined']['all']['summary'][k],k)
        if k in expected['totals']:same(a,expected['totals'][k],k)
    print(tag,ok,'hits',summary['false'],'false',summary['missed'],'missed',
          f"F1 {summary['f1']:.4f}, count WAPE {summary['volume_wape']:.3%}")
    return len(summary)


def audit(report):
    refs={}
    log=load(report)
    checkfile(HERE/'locked.json',log['lock'])
    total=0
    for key,proof in log['checks'].items():total+=compare(key,proof,refs)
    print('Verified',total,'fields in',len(log['checks']),'model or calibration trials')


def corpus():
    x=load(RESULT/'corpus.json')
    for f,h in x['files'].items():checkfile(RESULT/f,h)
    count=Counter()
    origins={}
    scans=set()
    for c in table(RESULT/'clips.csv'):
        s=c['split']
        check(origins.setdefault(c['city'],s)==s and c['sha_rgb'] not in scans,'split overlap')
        check(not int(c['train_used']) or s=='train','training overlap')
        scans.add(c['sha_rgb'])
        p=DATA/'corpus/score'/c['sequence']
        checkfile(p/'summary.json',c['sha_table'])
        a=load(p/'summary.json')
        check(a['sha_rgb']==c['sha_rgb'] and int(c['frames'])==a['frames'],'wrong capture')
        check(sum(int(r['n_keep']) for r in table(p/'audit.csv'))==int(c['visible_boxes']),'label total')
        count[s]+=int(c['frames'])
    for k,n in count.items():check(n==x['splits'][k]['frames'],'split count')
    check(len(origins)==5 and len(scans)==40,'coverage')
    print('Verified',len(origins),'cities',len(scans),'clips',dict(count))


if __name__=='__main__':
    if len(sys.argv)>1:audit(Path(sys.argv[1]))
    else:
        audit(RESULT/'audit.json');corpus()
