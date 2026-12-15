"""Causal timing audit of image-only counters. One polling opportunity per eight game ticks.
A delivered frame can still be too late, poorly spaced or uninformative.
"""
from collections import Counter,defaultdict
from pathlib import Path
import argparse
import csv
import re
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit import RUNS,EVID,audit,quant,rows,check,write_csv,to_json,digest

def pct(num,den):
    return round(100*num/den,3) if den else None

def metric(x,q=50):
    return quant(x,q) if len(x) else None

def check_poll(r,found):
    check(int(found['complete_tick'])<=int(r['tick']),'Polled before worker reply')
    check(all(float(r[k])==float(found[k]) for k in ('span','valid','gap')),'Altered camera window')
    at=float(r['sample_t'])
    check(abs(at-float(found['t']))<.001,'Stale substitution')
    delay=int(r['tick'])-at
    check(abs(float(r['age'])-delay)<.001,'Inconsistent age')
    good=0<=delay<=28 and float(found['valid'])>=104 and float(found['gap'])<=21 and float(found['model_ms'])>=0
    check(r['usable']==str(int(good)),'Freshness predicate differs')
    return good,delay

def save(folder,file,table):
    if not table:return
    fields=list(table[0])
    write_csv(folder/file,fields,([row[k] for k in fields] for row in table))

def batch_audit(folder,exposures,survey):
    path=folder/'batches.csv'
    batch=(folder/'batch.txt').exists()
    check(path.exists()==batch,'Missing or unexpected GPU strip log')
    schedules={int(r['unity']):int(r['scheduled']) for r in rows(folder/'renders.csv') if int(r['scheduled'])}
    coverage=Counter(int(x['unity']) for v in exposures.values() for x in v)
    check(coverage==schedules,'Exposure schedule differs from actual callbacks')
    if not batch:return dict(mode='direct',render_frames=len(coverage),images=sum(coverage.values()))
    logs=list(rows(path))
    check(len(logs)==len(coverage) and {int(r['unity']):int(r['images']) for r in logs}==coverage,'GPU strip size mismatch')
    tests={}
    for row in logs:
        n=int(row['images'])
        order=int(row['order'])
        check(abs(order)==1 and min(float(row[k]) for k in ('submit_ms','read_ms','dispatch_ms'))>=0,'Bad read timing')
        check(int(row['tested'])==int(n not in tests),'Untested strip size')
        if n not in tests:
            check(f'CPU/GPU pixel check n={n} order={order} byte-identical' in survey,'No readback parity')
            tests[n]=order
        check(tests[n]==order,'Pixel order drift')
    return dict(mode='gpu',render_frames=len(logs),images=sum(coverage.values()),calibration=tests,
        read_p50_ms=metric([float(r['read_ms']) for r in logs]),read_p95_ms=metric([float(r['read_ms']) for r in logs],95))

def analyse(folder, verify=True):
    counts,width,pool,interval,rig=(folder/'optics.txt').read_text().splitlines()
    counts=list(map(int,counts.split(',')))
    width=int(width)
    interval=int(interval)
    rate=(folder/'capture.txt')
    rate=int(rate.read_text()) if rate.exists() else 0
    check(width%256==0 and width>=512,'Use multiples of 256 ticks')
    poses=list(rows(folder/'poses.csv'))
    survey=(folder/'survey.log').read_text(encoding='utf8')
    clip_file=folder/'range.txt'
    far=int(clip_file.read_text().strip()) if clip_file.exists() else 550
    if clip_file.exists():check(f'Station far clip m={far}' in survey,'Wrong lens range')
    tracker=(folder/'tracker.txt').read_text().strip() if (folder/'tracker.txt').exists() else 'Original'
    check(len(re.findall('Session mute confirmed camera block ',survey))==len(counts),'Block mute check')
    motion={int(r['tick']):float(r['wall_ms']) for r in rows(folder/'cost.csv')}
    sample,computed,lookup=defaultdict(list),defaultdict(list),defaultdict(list)
    received=set()
    for r in rows(folder/'exposures.csv'):
        key=int(r['block']),int(r['site'])
        sample[key].append(r)
        if int(r['accepted']):received.add((*key,int(r['index']),float(r['t'])))
    done=set()
    for r in rows(folder/'optical.csv'):
        key=int(r['round']),int(r['site'])
        k=(*key,int(r['frame']),float(r['t']))
        check(k in received and k not in done,'Missing/duplicated frame')
        done.add(k)
        check(float(r['total_ms'])>=0 and float(r['queue_ms'])>=0,'Negative wall time')
        computed[key].append(r)
    for r in rows(folder/'fresh.csv'):
        key=int(r['block']),int(r['site'])
        lookup[key].append(r)
    meta=audit(folder) if verify else {}
    meta['readback']=batch_audit(folder,sample,survey)
    meta.update(workers=int((folder/'workers.txt').read_text()),devices=re.findall(r'Optical worker device (.*)',survey),
        worker_cpu_ms=[float(v) for v in re.findall(r'Worker CPU ms=([0-9.]+)',survey)],
        model_manifest=digest(folder/'worker.json'),blocked_at_end=len(received-done),capture_rate=rate,
        proposals_sha256=digest(folder/'features.bin') if (folder/'features.bin').is_file() else None,
        returned_including_warmup=len(done))
    blocks=[]
    sites=[]
    for block,budget in enumerate(counts,1):
        t0=width*(block-1)
        t1=t0+width
        warm=t0+256
        expected=(t1-warm)//8
        real=(motion[t1]-motion[warm])/1000
        sites_used={(round(float(r['x']),1),round(float(r['z']),1)) for r in poses[:budget]}
        extent=np.ptp(np.array(list(sites_used)),axis=0)
        parameters=dict(run=folder.name,block=block,budget=budget,locations=len(sites_used),readback=meta['readback']['mode'],
                        tracker=tracker,workers=meta['workers'],far_m=far,
                        width_m=round(float(extent[0]),1),
                        depth_m=round(float(extent[1]),1),capture=rate,readers=int(pool),period=interval,rig=int(rig))
        polling=defaultdict(int)
        obs=[]
        errors=[]
        age=[]
        dt=[]
        costs=[]
        for site in range(budget):
            key=block,site
            frames=computed[key]
            lookup_frames={int(r['frame']):r for r in frames}
            check([int(x['frame']) for x in frames]==list(range(len(frames))),'Noncontiguous camera index')
            check(all(float(f['t'])<float(g['t']) for f,g in zip(frames,frames[1:])),'Nonmonotone image time')
            emitted=[r for r in sample[key] if warm<=float(r['t'])<t1]
            answers=[r for r in frames if warm<=float(r['t'])<t1]
            queried=[r for r in lookup[key] if warm<=int(r['tick'])<t1]
            check(len(set(int(x['tick'])//8 for x in queried))==len(queried),'Double polling')
            usable,warmup,stale,gaps,early=0,0,0,0,0
            lag=[]
            codes=['m']*expected
            for r in queried:
                slot=(int(r['tick'])-warm)//8
                i=int(r['index'])
                if i<0:
                    check(not int(r['usable']),'Phantom observation')
                    codes[slot]='n'
                    warmup+=1
                    continue
                found=lookup_frames[i]
                good,delay=check_poll(r,found)
                lag.append(delay)
                codes[slot]='v' if good else 'e' if delay<0 else 's' if delay>28 else 'i'
                if good:
                    usable+=1
                    polling[int(r['tick'])//8]+=1
                elif delay<0:early+=1
                elif delay>28:stale+=1
                else:gaps+=1
            spacing=np.diff([float(v['t']) for v in answers]).tolist()
            age.extend(lag);dt.extend(spacing)
            costs.extend(float(x['render_ms']) for x in emitted)
            obs.extend(answers)
            missed=expected-len(queried)
            passed=len([v for v in answers if float(v['model_ms'])>=0])
            accepted=sum(int(x['accepted']) for x in emitted)
            errors.append((usable,missed,warmup,early,stale,gaps,passed,accepted))
            sites.append(dict(**parameters,site=site,segment=int(poses[site]['segment']),offered=len(emitted),accepted=accepted,
                replies=len(answers),qualified_rgb=passed,boxes=sum(int(x['boxes']) for x in answers),
                warm_replies=len(frames)-len(answers),polls=''.join(codes),
                age_p50=metric(lag),age_p95=metric(lag,95),gap_p95=metric(spacing,95),
                expected=expected,usable=usable,missed=missed,no_result=warmup,ahead=early,stale=stale,insufficient=gaps,
                availability_pct=pct(usable,expected),sampling_pct=pct(passed,(t1-warm)/interval)))
        passed,missed,no_result,early,stale,gaps,valid,accepted=map(int,np.sum(errors,axis=0))
        check(passed+missed+no_result+early+stale+gaps==budget*expected,'Polling conservation')
        blocks.append(dict(**parameters,ticks=t1-warm,wall_s=round(real,3),ticks_per_s=round((t1-warm)/real,3),
            delivered=len(obs),qualified_rgb=valid,accepted=accepted,rgb_per_s=round(valid/real,3),
            rgb_per_site_sim_s=round(valid/budget/(t1-warm)*60,3),sampling_pct=pct(valid,budget*(t1-warm)/interval),
            usable=passed,expected=expected*budget,availability_pct=pct(passed,expected*budget),
            concurrent_all=sum(v==budget for v in polling.values()),opportunities=expected,
            simultaneous_pct=pct(sum(v==budget for v in polling.values()),expected),
            polling_missed=missed,no_result=no_result,ahead=early,stale=stale,insufficient=gaps,
            age_p50=metric(age),age_p95=metric(age,95),gap_p95=metric(dt,95),render_p50_ms=metric(costs),
            render_p95_ms=metric(costs,95),model_p50_ms=metric([float(x['model_ms']) for x in obs]),
            queue_p95_ms=metric([float(x['queue_ms']) for x in obs],95),reply_p95_ms=metric([float(x['total_ms']) for x in obs],95)))
    return blocks,sites,meta

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('names',nargs='+')
    cli.add_argument('--out',type=Path,default=EVID/'eyes')
    opts=cli.parse_args()
    blocks=[];sites=[];raw={}
    for name in opts.names:
        b,s,meta=analyse(RUNS/name)
        blocks+=b;sites+=s;raw[name]=meta
        for d in b:print(name,*(d[k] for k in ['budget','ticks_per_s','sampling_pct','availability_pct','simultaneous_pct','gap_p95','reply_p95_ms']))
    save(opts.out,'blocks.csv',blocks)
    save(opts.out,'sites.csv',sites)
    to_json(opts.out/'audit.json',raw)
if __name__=='__main__':main()
