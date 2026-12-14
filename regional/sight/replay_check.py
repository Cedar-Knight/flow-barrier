"""Read the recorded image replay proofs and recheck every native crossing.

This uses the Python standard library. It checks the live stream against
the archived digest and reconciles the separate inference and tracking pass.
A fresh run of dev/Proof.py additionally needs the untouched RGB originals.
"""
from __future__ import annotations
import argparse
from collections import Counter,defaultdict
from hashlib import sha256
import csv
import json
from math import isfinite
from pathlib import Path
import struct

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
STORAGE=ROOT/'build/regional/sight'
ORDER='span valid gap pairs_f in_f out_f stock_f stopped_f speed_f quality_f pairs_b in_b out_b stock_b stopped_b speed_b quality_b'.split()
CONFIRMED=['field01local','field01dense']


def require(value,msg):
    if not value:raise ValueError(msg)


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def filehash(path):
    h=sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):h.update(block)
    return h.hexdigest()


def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)


def groups(path,key):
    data=defaultdict(list)
    for row in rows(path):data[row[key]].append(row)
    return dict(data)


def stamped(path,info):
    for fname,h in info['files'].items():require(filehash(path/fname)==h,'different '+fname)


def inspect_wire(session,proof,mirror,selected):
    # Construct the digest directly from the logged C# float strings.
    h=sha256();total=Counter();clocks=defaultdict(list);n=0
    stream=session/'optical.csv'
    require(proof['observed']==filehash(stream),'stream hash')
    for a in rows(stream):
        key='camera-'+a['round']+'-'+a['site']+'.raw'
        require(int(a['frame'])==total[key],'ordering')
        n+=int(a['boxes'])
        total[key]+=1
        clocks[key].append((float(a['t']),float(a['offset'])))
        values=[float(a[k]) for k in ORDER]
        require(all(map(isfinite,values)),'non-finite state')
        h.update(struct.pack('<17f',*values))
    require(total==proof['lengths'] and sum(total.values())==proof['frames'] and n==proof['overlays'],'exposure count')
    require(h.hexdigest()==proof['sha_values'] and proof['values']==17*proof['frames'],'controller input digest')
    require(proof['model']==selected['model_sha'],'model')
    run=read(mirror/selected['model']/'run.json')
    require(run['model']==proof['model'],'replay model')
    require(len(run['captures'])==len(total),'capture count')
    shots={}
    for clip in run['captures']:
        name=clip['key'];j=int(name[1:3]);i=int(name[4:])
        k=f'camera-{j}-{i}.raw'
        require(clip['sha_rgb']==proof['rgb'][k] and clip['frames']==total[k],'different raw video')
        meta=mirror/'camera'/name/'mount.csv'
        require(clip['sha_mount']==filehash(meta),'different mounting geometry')
        for index,((t,x),p) in enumerate(zip(clocks[k],rows(meta),strict=True)):
            require(int(p['frame'])==index and float(p['time'])==t and float(p['offset'])==x,'pose clock')
            require([float(p[v]) for v in ['height','pitch','fov']]==[9.,24.,45.],'calibration')
        require(name not in shots,'duplicate field')
        shots[name]=clip
    return shots


def check_events(records,estimated,trips):
    # The trip number and render id are distinct. IDs may be reused by the
    # game. A camera site has one actual crossing per signed trial trip.
    require({int(a['trip']) for a in records}==set(trips) and len(records)==len(trips),'physical crossings')
    require([int(a['idx']) for a in records]==list(range(len(records))),'reference ids')
    require([int(a['idx']) for a in estimated]==list(range(len(estimated))),'detector ids')
    require(sum(bool(a['matched']) for a in records)==sum(bool(a['matched']) for a in estimated),'link counts')
    result=Counter(truth=len(records),predicted=len(estimated),matched=0)
    for a in records:
        truth=trips[int(a['trip'])]
        require(1-2*int(truth['direction'])==int(a['sign']),'direction')
        require(int(truth['spawn'])-32<=float(a['start'])<float(a['stop'])<=int(truth['retire'])+12,'off-trip passage')
        tag='in' if a['sign']=='1' else 'out'
        result[tag+'_truth']+=1
        if a['matched']:
            b=estimated[int(a['matched'])]
            require(b['matched']==a['idx'] and a['sign']==b['sign'],'nonreciprocal or wrong-way link')
            require(float(b['start'])<float(b['stop'])<=float(b['received']),'future sample')
            dt=abs(float(a['stop'])-float(b['stop']))
            dx=abs(float(a['x'])-float(b['x']))
            require(dt<=12 and dx<=2.25,'bad match')
            result['matched']+=1;result[tag+'_matched']+=1
            result['time_error']+=dt;result['position_error']+=dx
            result['speed_error']+=abs(float(a['speed'])-float(b['speed']))
    for b in estimated:
        require(b['sign'] in ('1','-1') and float(b['start'])<float(b['stop'])<=float(b['received']),'invalid observation')
        result['in_predicted' if b['sign']=='1' else 'out_predicted']+=1
    return result


def aggregate(group):
    counts=Counter()
    for obs in group:counts.update(obs)
    t,p,m=(counts[k] for k in ('truth','predicted','matched'))
    require(t>0 and p>=m and t>=m,'event totals')
    return dict(**counts,streams=len(group),false=p-m,missed=t-m,precision=m/p if p else None,
                recall=m/t,f1=2*m/(t+p),time_mae=counts['time_error']/m if m else None,
                lateral_mae=counts['position_error']/m if m else None,speed_mae=counts['speed_error']/m if m else None)


def check_session(name,plan):
    folder=STORAGE/name
    mirror=STORAGE/'readbacks'/name
    ledger=mirror/'native'
    proof=read(folder/'proof.json')
    clips=inspect_wire(folder,proof,mirror,plan)
    audited=read(folder/'verified.json')[name]
    require(proof['observed']==audited['optical'],'live stream')
    report=read(ledger/'metrics.json')
    stamped(ledger,report)
    require(report['prediction']==filehash(mirror/plan['model']/'run.json'),'cache drift')
    require([report[f] for f in ('high','low','outer')]==[plan['high'],plan['low'],8.75],'not the deployed parameters')
    watch={r['clip']:r for r in rows(HERE.parent/'vision/evidence'/('watch-'+name+'.csv'))}
    actual=groups(ledger/'reference.csv','site')
    predicted=groups(ledger/'counts.csv','site')
    advice=groups(ledger/'advice.csv','round')
    require(set(clips)==set(actual)==set(report['clips'])==set(watch) and set(predicted)<=set(actual),'stream list')
    require(set(advice)=={str(r['number']) for r in audited['rounds']},'round list')
    by_method=defaultdict(list);decisions=0;seen=set()
    if name in CONFIRMED:
        task,=[r for r in plan['jobs'] if r['name']==name]
        require(task['save_rgb'],'not an RGB-audit session')
    for r in audited['rounds']:
        i=r['number']
        method=task['cases'][i-1]['method'] if name in CONFIRMED else 'pilot'+str(r['sites'])
        home=folder/(f"run-{i:02d}-"+r['profile'])
        trips={int(q['id']):q for q in rows(home/'trips.csv') if q['policy']=='tidal'}
        require(len(trips)==r['trips_per_arm'],'trip total')
        for d,record in zip(rows(home/'decisions.csv'),advice[str(i)],strict=True):
            require(d['frame']==record['t'] and d['width']==record['width'] and d['source']==record['source'],'different decision clock')
            require(d['policy']==record['recorded']==record['recomputed'] and record['usable']==d['usable'],'replay policy')
            decisions+=1
        for j in range(r['sites']):
            s=f'r{i:02d}s{j}'
            seen.add(s)
            counts=check_events(actual[s],predicted.get(s,[]),trips)
            ref=report['clips'][s]
            require((counts['truth'],counts['predicted'],counts['matched'])==
                    (ref['reference'],ref['observed'],ref['matches']),'different scores')
            require(clips[s]['frames']==ref['n']==int(watch[s]['packets']),'different sample count')
            require(int(watch[s]['pairs'])==counts['predicted'] and watch[s]['mount']==clips[s]['sha_mount']
                    and watch[s]['predictions']==clips[s]['output'],'watch and scorer disagree')
            counts.update(frames=ref['n'],reviews=int(bool(watch[s]['review'])))
            by_method[method].append(counts)
    require(seen==set(clips),'unclaimed camera log')
    total=aggregate([a for v in by_method.values() for a in v])
    require(total['frames']==proof['frames'] and decisions==sum(a['steps'] for a in audited['rounds']),'incomplete replay')
    return dict(name=name,proof=filehash(folder/'proof.json'),verified=filehash(folder/'verified.json'),
                scores=filehash(ledger/'metrics.json'),watch=filehash(HERE.parent/'vision/evidence'/('watch-'+name+'.csv')),
                values=proof['values'],decisions=decisions,overall=total,
                methods={k:aggregate(v) for k,v in by_method.items()})


def compile_report(names):
    here=HERE/'matrix.json'
    plan=read(here)
    results=[check_session(label,plan) for label in names]
    fields=('frames','truth','predicted','matched','reviews','streams')
    raw=dict(totals={k:sum(r['overall'][k] for r in results) for k in fields},
             decisions=sum(r['decisions'] for r in results),values=sum(r['values'] for r in results),
             sessions=results,code=filehash(Path(__file__)),matrix=filehash(here))
    return raw


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--session',nargs='+')
    p.add_argument('--write',type=Path)
    args=p.parse_args()
    expected=compile_report(args.session or CONFIRMED)
    dest=args.write or (None if args.session else HERE/'evidence/replay.json')
    if dest:
        if args.write and not dest.exists():
            with dest.open('x',encoding='utf8',newline='\n') as f:
                json.dump(expected,f,sort_keys=True,indent=2,allow_nan=False);f.write('\n')
        require(read(dest)==expected,'published replay checks')
    for r in expected['sessions']:
        for k,v in r['methods'].items():print(r['name'],k,v['truth'],v['predicted'],v['matched'],round(v['f1'],4))
    print(expected['totals'],expected['decisions'],'decisions',expected['values'],'state values')


if __name__=='__main__':main()
