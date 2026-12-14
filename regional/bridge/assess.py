"""Join independently cached RGB-only detections to paired engine records."""
from __future__ import annotations
from bisect import bisect_left
import argparse
import csv
import math
import re
import shutil
import sys
from experiment import HERE,ROOT,WORK,VISION,OUT,LOCK,digest,read,ensure,validate
from recheck import verify_window,gates,rows,compile_metrics,paired,statistics,report

sys.path.insert(0,str(VISION))
from score import report_clip,cache,results,Settings
from reference import Reference
from records import to_json
import line_watch

GATE=[a+'_'+k for a in ('near','far') for k in ('idx','pixels','static_lost','keep')]
KEYS='clip event track sign start stop observed x speed matched'.split()
EVENT=KEYS+['large','occluded']+GATE
TIME='clip end sign true count target advice stock estimated_stock queue estimated_queue coverage'.split()


def write(f,fields,seq):
    with f.open('w',encoding='utf-8',newline='') as s:
        w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n')
        w.writeheader();w.writerows(seq)


def passage(subject,n,clip,stamp,match):
    return dict(clip=clip,event=str(n),track=str(subject.key),sign=str(subject.sign),
                start=str(float(subject.start)),stop=str(float(subject.stop)),observed=str(float(stamp)),
                x=str(float(subject.x)),speed=str(float(subject.speed)),matched=str(match.get(n,'')))


def tables(corpus,outputs,clip,cfg):
    ref=Reference(corpus,clip)
    x,_=cache(outputs,ref)
    counts,st=report_clip(ref,cfg,x)
    cached=results(counts)
    truth=[]
    for n,e in enumerate(st['ref']):
        observed=ref.times[bisect_left(ref.times,e.stop)]
        r=passage(e,n,clip,observed,st['links'])
        r.update(large=int(e.large),occluded=int(e.occluded))
        truth.append(r)
    for r,v in zip(truth,gates(truth,ref.times,rows(corpus/'score'/clip/'bodies.csv.gz')),strict=True):
        r.update(v)
    reverse={b:a for a,b in st['links'].items()}
    pred=[passage(e,n,clip,st['observed'][n],reverse) for n,e in enumerate(st['pred'])]
    windows=[]
    for l,r in zip(st['left'],st['right'],strict=True):
        ensure(l['sign']==r['sign'] and l['end']==r['end'],'window direction')
        windows.append(dict(clip=clip,end=l['end'],sign=l['sign'],true=l['volume'],count=r['volume'],
               target=l['vote'],advice=r['vote'],stock=l['stock'],estimated_stock=r['stock'],
               queue=l['queue'],estimated_queue=r['queue'],coverage=l['coverage']))
    verify_window([{k:str(x) for k,x in w.items()} for w in windows])
    check=statistics(truth,pred,windows)
    for k in ('true','matched','predicted','f1','recall','precision','decisions'):
        ensure(cached[k]==check[k],'model metric '+k)
    ensure(cached['volume_wape']==check['wape'],'interval error')
    return truth,pred,windows


def score(name):
    cfg=validate()
    dest=WORK/name
    corpus=dest/'corpus';outputs=dest/'predictions'
    meta=read(outputs/'run.json')
    plan=corpus/'audit'/(name+'.json')
    ensure(meta['kind']=='lens' and meta['device']==cfg['device'] and meta['threads']==cfg['threads'] and
           meta['model']==cfg['weights'] and read(plan)['layout']==digest(LOCK),'wrong tool')
    ensure(all(digest(VISION/k)==h for k,h in meta['code'].items()),'predictor version')
    ensure([q['key'] for q in meta['captures']]==read(plan)['sealed'],'incomplete predictions')
    content=[[],[],[]]
    for src in meta['captures']:
        key=src['key']
        saved=read(corpus/'score'/key/'summary.json')
        ensure(src['sha_rgb']==saved['sha_rgb'] and src['frames']==saved['frames'] and
              src['sha_mount']==digest(corpus/'camera'/key/'mount.csv') and
              src['output']==digest(outputs/(key+'.npz')),'incorrect prediction provenance')
        stats=tables(corpus,outputs,key,Settings(**cfg['settings']))
        for group,block in zip(content,stats,strict=True):group.extend(block)
        print(key,len(stats[0]),len(stats[1]),'matched',sum(bool(q['matched']) for q in stats[0]),flush=True)
    folder=dest/'results'
    folder.mkdir(exist_ok=False)
    to_json(folder/'inputs.json',dict(layout=digest(LOCK),name=name,audit=digest(plan),
                                    predictions=digest(outputs/'run.json')))
    for f,header,block in zip(('events','predictions','windows'),(EVENT,KEYS,TIME),content,strict=True):
        write(folder/(f+'.csv'),header,block)
    watches=list(line_watch.replay(outputs,corpus/'camera',name,cfg['settings']['outer']))
    write(folder/'watch.csv',list(watches[0]),watches)
    measure=compile_metrics(folder)
    for r in watches:
        expected=sum(o['clip']==r['clip'] for o in content[1])
        ensure(expected==r['pairs'],'pulse and event counts differ')
    to_json(folder/'summary.json',measure)
    report(measure)


def rehearsal():
    # Exercise both the primary scorer and our new row-level reconstruction
    # on previously completed development signals. Never reselect a lens.
    base=ROOT/'build/regional/vision'
    selected=read(VISION/'locked.json')['candidates']['units02']
    settings=Settings(**selected['settings'])
    sources=read(base/'evaluation/units02-wide/metrics.json')['prediction']
    for clip in ('garden01','garden03'):
        a,p,w=tables(base/'corpus',base/'predictions'/sources,clip,settings)
        old=next(r for r in rows(VISION/'evidence/performance.csv') if
                 r['trial']=='units02-wide' and r['level']=='sequence' and r['group']==clip)
        observed=statistics(a,p,w)
        ensure(observed['matched']==int(old['matched']) and math.isclose(observed['f1'],float(old['f1'])),'development score')
        eq=paired(a,a)
        ensure(not eq['recovered'] and not eq['lost'] and eq['retained']==observed['matched'],'self comparison')
        print(clip,'reproduced',observed['matched'],'of',observed['true'],'crossings')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('name',nargs='?')
    cli.add_argument('--rehearse',action='store_true')
    cli.add_argument('--publish',action='store_true')
    q=cli.parse_args()
    if q.rehearse:rehearsal()
    else:
        ensure(q.name and re.fullmatch('[A-Za-z0-9_-]{1,32}',q.name),'input folder')
        if not q.publish:score(q.name)
        else:
            validate()
            folder=WORK/q.name/'results'
            ensure(compile_metrics(folder)==read(folder/'summary.json'),'need verified measurements')
            shutil.copytree(folder,OUT)
            ensure(compile_metrics(OUT)==read(OUT/'summary.json'),'publication')
