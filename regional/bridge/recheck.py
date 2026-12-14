"""Recalculate the new paired mount results without a game or ML libraries."""
from __future__ import annotations
import argparse
from collections import defaultdict
from bisect import bisect_left
import csv
import gzip
from math import isclose
from statistics import median
from experiment import HERE,OUT,WORK,VISION,LOCK,COUNT,read,digest,ensure


def rows(path):
    op=gzip.open if path.suffix=='.gz' else open
    with op(path,'rt',encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)


def ratio(a,b):return a/b if b else None


def indexed(results,group,fn):
    entries=[r for r in rows(results/fn) if r['clip']==group]
    ensure([int(r['event']) for r in entries]==list(range(len(entries))),'record order')
    return entries


def gates(events,times,bodies):
    # For each line, inspect the two frames around the front unit crossing.
    needed={}
    for m in events:
        key=int(m['track'])
        for field in ('start','stop'):
            i=bisect_left(times,float(m[field]))
            ensure(0<i<len(times),'missing pair')
            needed[key,i-1]=needed[key,i]=None
    for r in bodies:
        point=int(r['track']),int(r['frame'])
        if point in needed and r['role']=='0':
            ensure(needed[point] is None,'reused track')
            needed[point]=r
    ensure(all(v is not None for v in needed.values()),'missing geometry')
    for m in events:
        direction=int(m['sign'])
        key=int(m['track'])
        item={}
        for line,name in ((20,'near'),(30,'far')):
            stamp=float(m['start' if (direction==1)==(line==20) else 'stop'])
            i=bisect_left(times,stamp)
            x,y=needed[key,i-1],needed[key,i]
            a,b=float(x['z']),float(y['z'])
            ensure(direction*(a-line)<0<=direction*(b-line),'unconfirmed crossing')
            f=(line-a)/(b-a)
            ensure(abs(times[i-1]+f*(times[i]-times[i-1])-stamp)<1e-5,'interpolation error')
            if stamp==float(m['stop']):
                lateral=float(x['x'])+f*(float(y['x'])-float(x['x']))
                ensure(abs(lateral-float(m['x']))<1e-5,'crossing position')
            item[name+'_idx']=i
            for attr in ('pixels','static_lost','keep'):
                item[name+'_'+attr]=int(x[attr])+int(y[attr])
        yield item


def verify_events(truth,pred):
    linked={}
    unlinked=set()
    for a in truth:
        key=a['event']
        ensure(int(a['sign']) in (-1,1) and 0<=float(a['start'])<float(a['stop']),'truth')
        if not a['matched']:
            unlinked.add(key)
            continue
        z=int(a['matched'])
        ensure(0<=z<len(pred) and z not in linked,'multiple assignment')
        p=pred[z]
        ensure(p['matched']==key and a['sign']==p['sign'],'inconsistent hit')
        ensure(abs(float(a['stop'])-float(p['stop']))<=12 and abs(float(a['x'])-float(p['x']))<=2.25,'out of band')
        linked[z]=key
    for i,p in enumerate(pred):
        ensure(p['matched']==linked.get(i,''),'stray match')
        ensure(0<=float(p['start'])<float(p['stop'])<=float(p['observed'])+.000001,'noncausal passage')
        if not p['matched']:
            for k in unlinked:
                a=truth[int(k)]
                ensure(p['sign']!=a['sign'] or abs(float(p['stop'])-float(a['stop']))>12
                       or abs(float(p['x'])-float(a['x']))>2.25,'unused direct match')
    return len(linked)


def statistics(truth,pred,windows,check=True):
    hits=verify_events(truth,pred) if check else sum(bool(m['matched']) for m in truth)
    volume=sum(int(a['true']) for a in windows)
    estimated=sum(int(a['count']) for a in windows)
    errors=sum(abs(int(a['true'])-int(a['count'])) for a in windows)
    votes=[a for a in windows if int(a['sign'])==1]
    lead=sum(int(a['far_pixels']) for a in truth)
    lost=sum(int(a['far_static_lost']) for a in truth)
    return dict(true=len(truth),predicted=len(pred),matched=hits,missed=len(truth)-hits,extra=len(pred)-hits,
               precision=ratio(hits,len(pred)),recall=ratio(hits,len(truth)),f1=ratio(2*hits,len(truth)+len(pred)),
               windows=len(windows),window_truth=volume,window_estimate=estimated,absolute=errors,wape=ratio(errors,volume),
               decisions=len(votes),agreed=sum(a['target']==a['advice'] for a in votes),
               wrong=sum(int(a['target'])*int(a['advice'])<0 for a in votes),
               spurious=sum(int(a['target'])==0 and int(a['advice'])!=0 for a in votes),
               no_far_pixels=sum(int(m['far_pixels'])==0 for m in truth),far_loss=ratio(lost,lost+lead))


def paired(a,b):
    keep=gain=lost=neither=0
    for old,new in zip(a,b,strict=True):
        ensure(all(old[f]==new[f] for f in ('event','track','sign','start','stop','x','large')),'different vehicles')
        x=bool(old['matched']);y=bool(new['matched'])
        if x and y:keep+=1
        elif x:lost+=1
        elif y:gain+=1
        else:neither+=1
    return dict(retained=keep,recovered=gain,lost=lost,both_missed=neither,net=gain-lost)


def confirm_pair(corpus,config,proof):
    from hashlib import sha256
    for file,key,fields in [
        ('poses','actors','frame slot vehicle track model x y z rx ry rz ux uy uz fx fy fz flags leader parked'),
        ('frames','clock','frame unity reference timer offset fov draws proof')]:
        first,second=[corpus/'score'/config[v]/(file+'.csv.gz') for v in ('high','low')]
        h=sha256();total=0
        for row,alt in zip(rows(first),rows(second),strict=True):
            values=tuple(row[k] for k in fields.split())
            ensure(values==tuple(alt[k] for k in fields.split()),'scene mismatch')
            total+=1
            h.update((','.join(values)+'\n').encode('ascii'))
        ensure(total==proof[key]['length'] and h.hexdigest()==proof[key]['sha256'],'different scene snapshots')


def verify_window(windows):
    for forward,back in zip(windows[::2],windows[1::2],strict=True):
        ensure((forward['sign'],back['sign'])==('1','-1') and forward['end']==back['end'],'direction')
        ensure(float(forward['coverage'])==float(back['coverage']),'coverage')
        for prefix,n,qty,slow in (('target','true','stock','queue'),('advice','count','estimated_stock','estimated_queue')):
            p,q=[int(w[n])+.75*float(w[qty])+1.75*float(w[slow]) for w in (forward,back)]
            expect=0
            if float(forward['coverage'])>=.88 and abs(p-q)>=2 and max(p,q)>=3 and abs(p-q)>=.22*(p+q):
                expect=1 if p>q else -1
            ensure(int(forward[prefix])==int(back[prefix])==expect,'demand vote calculation')


def check_view(corpus,key,truth,pred,windows):
    root=corpus/'score'/key
    summary=read(root/'summary.json')
    ensure(all(digest(root/k)==sha for k,sha in summary['files'].items()),'visibility data')
    frames=list(rows(corpus/'camera'/key/'mount.csv'))
    times=[float(r['time']) for r in frames]
    ensure(len(times)==summary['frames']==COUNT and times[0]==0 and all(x<y for x,y in zip(times,times[1:])),'time sequence')
    for ev,record in zip(truth,gates(truth,times,rows(root/'bodies.csv.gz')),strict=True):
        ensure(all(int(ev[k])==v for k,v in record.items()),'line support')
    ensure(len(windows)==2*int(times[-1]//256),'window length')
    for a in truth:
        frame=bisect_left(times,float(a['stop']))
        ensure(times[frame]==float(a['observed']),'reference exposure')
    verify_window(windows)
    for i,w in enumerate(windows):
        end,sign=int(w['end']),int(w['sign'])
        ensure(sign in (-1,1) and end==256*(i//2+1),'bad interval')
        for group,keyname in ((truth,'true'),(pred,'count')):
            observed=sum(int(a['sign'])==sign and end-256<float(a['observed'])<=end for a in group)
            ensure(observed==int(w[keyname]),'count reproduction')
    day=list(rows(root/'audit.csv'))
    return dict(frames=len(times),night=sum(r['day']=='0' for r in day),last=times[-1],
               median_gap=median(t-s for s,t in zip(times,times[1:])),
               rain=[min(float(r['rain']) for r in day),max(float(r['rain']) for r in day)],
               height=float(frames[0]['height']),pitch=float(frames[0]['pitch']))


def compile_metrics(folder):
    # Require the actual trial code and model choice to remain unchanged.
    layout=read(LOCK)
    for k,v in layout['protocol'].items():ensure(digest(HERE/k)==v,'follow-up source')
    for k,v in layout['base'].items():ensure(digest(VISION/k)==v,'base source')
    note=read(folder/'inputs.json')
    ensure(note['layout']==digest(LOCK),'trial')
    name=note['name']
    corpus=WORK/name/'corpus'
    audit=read(corpus/'audit'/(name+'.json'))
    ensure(audit['layout']==digest(LOCK) and audit['inventory']==digest(corpus/'digests.csv'),'archive')
    ensure(digest(corpus/'audit'/(name+'.json'))==note['audit'] and
           digest(WORK/name/'predictions/run.json')==note['predictions'],'audit')
    before={r['rgb_sha256'] for r in rows(VISION/'evidence/frames.csv')}
    pics=list(rows(corpus/'digests.csv'))
    ensure(len(pics)==layout['images'] and sum(p['sha256'] in before for p in pics)==audit['identical_to_prior'],'image inventory')
    score={}
    pooled={k:[[],[],[]] for k in ('high','low')}
    union=defaultdict(int)
    for order,p in enumerate(layout['pairs']):
        confirm_pair(corpus,p,audit['snapshot'][p['id']])
        items={};sets={}
        for v in ('high','low'):
            key=p[v]
            truth=indexed(folder,key,'events.csv')
            pred=indexed(folder,key,'predictions.csv')
            win=[a for a in rows(folder/'windows.csv') if a['clip']==key]
            stats=statistics(truth,pred,win)
            meta=check_view(corpus,key,truth,pred,win)
            ensure(abs(meta['height']-p['height' if v=='high' else 'lower'])<1e-4 and
                   abs(meta['pitch']-p['pitch' if v=='high' else 'tilt'])<1e-4,'unexpected height')
            items[v]=dict(**stats,**meta)
            sets[v]=(truth,pred,win)
            if order<2:
                for result,data in zip(pooled[v],sets[v],strict=True):result.extend(data)
        for r1,r2 in zip(sets['high'][2],sets['low'][2],strict=True):
            ensure(all(r1[k]==r2[k] for k in ('end','sign','target','true')),'reference advice')
        items['pairs']=paired(sets['high'][0],sets['low'][0])
        ensure(items['high']['last']==items['low']['last'],'clock mismatch')
        if order<2:
            for k,x in items['pairs'].items():union[k]+=x
        score[p['id']]=items
    bridge={k:statistics(*z,check=False) for k,z in pooled.items()}
    ensure(bridge['low']['matched']-bridge['high']['matched']==union['net'],'paired effect')
    bridge['pairs']=dict(union)
    return dict(sites=score,bridge=bridge,frames=len(pics),prior_images=audit['identical_to_prior'],
               name=name,layout=digest(LOCK),files={p.name:digest(p) for p in folder.iterdir()
                 if p.name in ('inputs.json','events.csv','predictions.csv','windows.csv','watch.csv')})


def report(q):
    for k,r in list(q['sites'].items())+[('bridge',q['bridge'])]:
        print(k,r['high']['matched'],r['low']['matched'],'of',r['high']['true'],
              'extra',r['high']['extra'],r['low']['extra'],r['pairs'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=str)
    q=p.parse_args()
    target=WORK/q.source/'results' if q.source else OUT
    measured=compile_metrics(target)
    ensure(measured==read(target/'summary.json'),'different published results')
    report(measured)
