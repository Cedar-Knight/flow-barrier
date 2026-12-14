"""Independent event, queue and image evaluation on sealed optical replays."""
import argparse
import json
from collections import Counter
from dataclasses import asdict,replace
import time
import numpy as np
from scipy.optimize import linear_sum_assignment
from reference import Reference,WORK
from plan import BASE
from labels import inventory
from boxes import Measures
from tracking import Settings,Monitor
from window import windows,PERIOD
from records import check,write_csv,digest,to_json

# Gates are in engine reference frames and road metres. Use both a time and
# a lateral gate so that adjacent lanes at a busy light remain distinguishable.
TIME_TOL=12.
LATERAL_TOL=2.25
SPEED_BIN=256


def match(truth,events):
    if not truth or not events:return {}
    true=np.array([[v.sign,v.stop,v.x] for v in truth])[:,None,:]
    pred=np.array([[v.sign,v.stop,v.x] for v in events])[None,:,:]
    s,t,u=np.abs(true-pred).transpose(2,0,1)
    cost=(t/TIME_TOL)**2+(u/LATERAL_TOL)**2
    cost[(s>0)|(t>TIME_TOL)|(u>LATERAL_TOL)]=1e6
    i,j=linear_sum_assignment(cost)
    return {int(a):int(b) for a,b in zip(i,j) if cost[a,b]<1e6}


def infer(packets,items,cfg,save=False):
    tracker=Monitor(cfg)
    counts=np.zeros((len(packets),2,3))
    elapsed=[];pairs=[];times=[];lines=[];tracks=[]
    for packet,boxes in zip(packets,items,strict=True):
        before=time.perf_counter_ns()
        reading=tracker.sample(packet,boxes)
        for obj in reading.objects:
            q=counts[packet.frame,0 if obj.sign>0 else 1]
            q[0]+=1;q[1]+=int(obj.stopped);q[2]+=obj.speed
        pairs.extend(reading.pairs);lines.extend(reading.lines)
        times.extend([packet.time]*len(reading.pairs))
        elapsed.append((time.perf_counter_ns()-before)*1.e-6)
        if save:tracks.append(reading.objects)
    return counts,pairs,times,lines,elapsed,tracks


def pct(num,den):
    return float(num/den) if den else None


def combine(values):
    return sum(values,Counter())


def results(n):
    """Compute from pooled denominators, never average city percentages."""
    return dict(frames=n['frames'],direction_windows=n['windows'],true=n['true'],predicted=n['pred'],
        matched=n['tp'],false=n['pred']-n['tp'],missed=n['true']-n['tp'],
        precision=pct(n['tp'],n['pred']),recall=pct(n['tp'],n['true']),
        f1=pct(2*n['tp'],n['true']+n['pred']),bias=pct(n['pred']-n['true'],n['true']),
        total_wape=pct(n['abs_by_direction'],n['true']),
        volume_wape=pct(n['window_abs'],n['window_true']),volume_mae=pct(n['window_abs'],n['windows']),
        true_window_passages=n['window_true'],pred_window_passages=n['window_pred'],
        stock_mae=pct(n['stock_abs'],n['windows']),queue_mae=pct(n['queue_abs'],n['windows']),
        stock_sum_error=pct(n['stock_pred']-n['stock_true'],n['stock_true']),
        mean_stock=pct(n['stock_true'],n['windows']),mean_queue=pct(n['queue_true'],n['windows']),
        speed_mae=pct(n['speed_abs'],n['tp']),speed_wape=pct(n['speed_abs'],n['speed_true']),
        time_mae=pct(n['time_abs'],n['tp']),lateral_mae=pct(n['lateral_abs'],n['tp']),
        decision_agreement=pct(n['votes_match'],n['votes']),decisions=n['votes'],
        action_agreement=pct(n['actions_match'],n['actions']),actions=n['actions'],
        spurious_actions=n['spurious'],wrong_side=n['wrong'],
        large_recall=pct(n['large_hit'],n['large']),large=n['large'],
        occluded_recall=pct(n['occ_hit'],n['occ']),occluded=n['occ'],
        clear_recall=pct(n['clear_hit'],n['clear']),clear=n['clear'],
        missed_frames=pct(n['active']-n['visible'],n['active']),
        no_accepted_lead=n['unlabelled'],no_lead_pixels=n['no_pixels'],no_body_pixels=n['no_body'],
        freight=n['articulated'],freight_recall=pct(n['articulated_hit'],n['articulated']),truncated_windows=n['partial'])


def report_clip(ref,cfg,items,save=False,sensor=None):
    timebase=ref.times
    state,pred,times,lines,elapsed,tracks=infer(ref.feed.ticks,items,sensor or cfg,save)
    # Only after the prediction process has finished are the observations joined
    # to the reference. Engine-only windows follow the same sampling clock.
    true,stock,active,visible=ref.counts(cfg)
    pairs=match(true,pred)
    observed=[timebase[min(len(timebase)-1,np.searchsorted(timebase,c.stop))] for c in true]
    a=windows(timebase,stock,true,observed=observed)
    b=windows(timebase,state,pred,observed=times)
    check(len(a)==len(b),'Time ranges')
    n=Counter(frames=len(timebase),windows=len(a),true=len(true),pred=len(pred),tp=len(pairs),
              active=int(active.sum()),visible=int(visible.sum()),partial=int(timebase[-1]%PERIOD>0))
    by=[]
    for sign in (1,-1):
        u=sum(e.sign==sign for e in true);v=sum(e.sign==sign for e in pred)
        m=sum(true[k].sign==sign for k in pairs)
        n['abs_by_direction']+=abs(u-v)
        by.append((ref.key,sign,u,v,m))
    for x,y in zip(a,b):
        for field in ('stock','queue'):
            n[field+'_abs']+=abs(x[field]-y[field])
            n[field+'_true']+=x[field]
            n[field+'_pred']+=y[field]
        n['window_abs']+=abs(x['volume']-y['volume'])
        n['window_true']+=x['volume'];n['window_pred']+=y['volume']
        if x['sign']==1:
            n['votes']+=1
            n['votes_match']+=int(x['vote']==y['vote'])
            if x['vote']:
                n['actions']+=1
                n['wrong']+=int(x['vote']*y['vote']<0)
                n['actions_match']+=int(x['vote']==y['vote'])
            elif y['vote']:n['spurious']+=1
    for i,x in enumerate(true):
        for tag,include in (('large',x.large),('occ',x.occluded),('clear',not x.occluded),('articulated',x.articulated)):
            if include:
                n[tag]+=1;n[tag+'_hit']+=int(i in pairs)
        n['unlabelled']+=int(x.seen==0)
        n['no_pixels']+=int(not x.any_lead_pixels)
        n['no_body']+=int(not x.any_vehicle_pixels)
        if i not in pairs:continue
        y=pred[pairs[i]]
        n['speed_abs']+=abs(x.speed-y.speed)
        n['speed_true']+=x.speed
        n['time_abs']+=abs(x.stop-y.stop)
        n['lateral_abs']+=abs(x.x-y.x)
    return n,dict(directions=by,ref=true,pred=pred,observed=times,links=pairs,left=a,right=b,
                  tracks=tracks,ms=elapsed,objects=state,lines=lines)


def cache(folder,ref):
    data=np.load(folder/(ref.key+'.npz'),allow_pickle=False)
    offsets=data['offsets'];boxes=data['boxes']
    check(np.array_equal(ref.times,data['times']) and offsets[0]==0 and offsets[-1]==len(boxes) and
          np.all(offsets[:-1]<=offsets[1:]),'Lost predictions')
    dets=[boxes[a:b] for a,b in zip(offsets[:-1],offsets[1:])]
    return dets,data['elapsed']


def timing(ms):
    a=np.asarray(ms,float)
    return dict(samples=int(len(a)),mean_ms=float(a.mean()),p50_ms=float(np.percentile(a,50)),p95_ms=float(np.percentile(a,95)))


def evaluate(split,run,cfg,tag,save=True,survey=False):
    roster=inventory()
    clips=[key for key,v in roster.items() if v['split']==split]
    if split not in ('dev','test') or not clips:raise ValueError('Evaluation set')
    if split=='test':
        from freeze import approved
        approved(run,cfg,tag,survey)
    inbox=WORK/'predictions'/run
    prediction=json.loads((inbox/'run.json').read_text(encoding='ascii'))
    file_info={r['key']:r for r in prediction['captures']}
    check(set(file_info)==set(clips) and len(file_info)==len(prediction['captures']),'Unexpected data')
    group={'all':[],'day':[],'night':[],'moving':[],'fixed':[]}
    images={k:Measures() for k in group}
    entries={}
    intervals=[];directions=[];events=[];gt=[];bad=[];tracks=[];dur=[];alg=[];forward=[]
    for key in clips:
        src=Reference(WORK/'corpus',key)
        info=roster[key];q=file_info[key]
        check(q['sha_rgb']==src.audit['sha_rgb'] and q['sha_mount']==digest(WORK/'corpus/camera'/key/'mount.csv')
              and q['output']==digest(inbox/(key+'.npz')),'Replay or input changed')
        dets,ms=cache(inbox,src)
        forward.extend(ms)
        # One static number from the pre-image road survey. Never crop
        # the truth to the predictions or to the narrower detection gate.
        sensor=replace(cfg,outer=info['outer']+1.25) if survey else cfg
        n,d=report_clip(src,cfg,dets,save,sensor)
        alg.extend(d['ms']);dur.extend(np.array(ms)+d['ms'])
        phase='night' if int(src.exposure[len(src.exposure)//2]['day'])==0 else 'day'
        moving='moving' if float(info['offset0'])!=float(info['offset1']) else 'fixed'
        sets=('all',phase,moving,info['city'],key)
        for k in sets:
            group.setdefault(k,[]).append(n)
            if k not in images:images[k]=Measures()
        single=images[key]
        for i,(rows,truth) in enumerate(zip(dets,src.boxes)):
            for k in sets:
                hit=images[k].push(rows,truth)
            high=hit[rows[:,4]>=.30]
            false=int((high<0).sum())
            focus=int(truth[:,8].sum())
            missed=focus-int(truth[high[high>=0],8].sum())
            bad.append((key,i,focus,missed,false))
            if save:
                for o in d['tracks'][i]:tracks.append((key,i,*o))
        entries[key]=dict(summary=results(n),denominators=dict(n),detection=single.metrics(),view=info['view'],lateral_gate=sensor.outer,
            conditions=phase,ref=digest(WORK/'corpus/score'/key/'summary.json'),timing=timing(ms+d['ms']))
        print(key,n['true'],n['pred'],n['tp'],round(single.metrics()['ap50'],3),flush=True)
        directions.extend(d['directions'])
        for x,y in zip(d['left'],d['right']):
            intervals.append((key,x['interval'],x['end'],x['sign'],*[r[v] for v in
                     ('volume','stock','queue','speed','pressure','vote') for r in (x,y)],x['coverage']))
        rev={v:k for k,v in d['links'].items()}
        for i,e in enumerate(d['ref']):gt.append((key,i,*e,d['links'].get(i,'')))
        for i,e in enumerate(d['pred']):events.append((key,i,*e,d['observed'][i],rev.get(i,'')))
    groups={k:dict(summary=results(combine(batch)),denominators=dict(combine(batch)),
                   detection=images[k].metrics()) for k,batch in group.items() if k not in clips and batch}
    result=dict(parameters=asdict(cfg),split=split,prediction=run,tag=tag,survey=survey,sequences=entries,
        outputs=digest(inbox/'run.json'),combined=groups,total_ms=timing(dur),detect_ms=timing(forward),
        track_ms=timing(alg),protocol=dict(period=PERIOD,time_gate=TIME_TOL,lateral_gate=LATERAL_TOL))
    if save:
        path=WORK/'evaluation'/tag
        path.mkdir(exist_ok=False,parents=True)
        write_csv(path/'directions.csv','key sign actual counted matched',directions)
        write_csv(path/'reference.csv','key id token sign start stop x speed seen large occluded articulated any_lead_pixels any_vehicle_pixels matched',gt)
        write_csv(path/'estimates.csv','key id token sign start stop x speed score released matched',events)
        write_csv(path/'intervals.csv','key interval end sign volume est_volume stock est_stock queue est_queue speed est_speed pressure est_pressure vote est_vote coverage',intervals)
        write_csv(path/'failures.csv','key frame eligible missed false',bad)
        write_csv(path/'tracks.csv','key frame local detection x z speed sign slow quality',tracks)
        result['files']={f.name:digest(f) for f in path.glob('*.csv')}
        to_json(path/'metrics.json',result)
    print(json.dumps(groups['all']['summary'],ensure_ascii=False),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('split',choices=['dev','test'])
    parser.add_argument('run')
    parser.add_argument('tag')
    parser.add_argument('--high',default=.28,type=float)
    parser.add_argument('--low',default=.09,type=float)
    parser.add_argument('--stale',action='store_true')
    parser.add_argument('--survey',action='store_true')
    opts=parser.parse_args()
    evaluate(opts.split,opts.run,Settings(opts.high,opts.low,stale=opts.stale),opts.tag,survey=opts.survey)
