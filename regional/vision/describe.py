"""Tabulate archived visibility checks, light, weather, labels and frozen scores.

Reads game journals and the independent score review only. Does not alter
targets, model selection or the controller. Totals are computed from counts.
"""
from __future__ import annotations
import argparse
from collections import Counter,defaultdict
import csv
import gzip
from pathlib import Path
import json
from statistics import mean
from review import read,HERE,WORK,verify_locked,digest,rows,check
from records import write_csv,to_json
SCORES=WORK/'corpus/score'
DAYS={'fix':'Fix the Traffic','ferry':'Ferry Empire','garden':'City of Gardens',
      'crew':'Clean Up Crew','dam':'By The Dam'}
BANDS=(0,10,14,20,30,40,60,95)


def write_table(path,records):
    cols=list(records[0])
    check(all(set(k)==set(cols) for k in records),'column mismatch')
    write_csv(path,cols,[[v[k] for k in cols] for v in records])


def plan():
    baseline=HERE/'plans/manifest.json'
    extra=read(HERE/'freight/plan.json')
    check(digest(baseline)==extra['source'],'training plan changed')
    scenes={r['key']:r for r in read(baseline)['sequences']}
    for x in extra['clips']:
        check(x['key'] not in scenes and x['city'] in ('fix','ferry'),'extra city')
        scenes[x['key']]=dict(**x) if 'split' in x else dict(**x,split='train')
    return scenes


def check_training():
    lock=verify_locked()
    config=WORK/'models'/lock['choice']
    header=read(config/'setup.json')
    history=read(config/'curve.json')
    selected=read(config/'fit.json')['choice']
    exported=read(config/'export.json')
    check(len(history)==header['args']['epochs'] and history[selected['epoch']-1]==selected,'fit history')
    check(exported['checkpoint']==digest(config/'best.pt') and digest(config/'lens.onnx')==
          lock['candidates'][lock['choice']]['weights'],'checkpoint or export')
    scenes=plan()
    assignment={s:{k for k,r in scenes.items() if r['split']==s} for s in ('train','dev','test')}
    cities={s:{scenes[k]['city'] for k in keys} for s,keys in assignment.items()}
    check(sum(map(len,cities.values()))==len(set.union(*cities.values()))==5,'city leakage')
    check(set(header['learning'])==assignment['train']==set(header['proofs']) and
          set(header['tuning'])==assignment['dev'] and set(lock['keys'])==assignment['test'],'sequence leakage')
    discarded={}
    for key,q in header['proofs'].items():
        file=WORK/'quarantine'/key/'log.json'
        excluded=read(file)['exclude']
        check(digest(file)==q['digest'] and len(set(excluded))==len(excluded)==q['excluded'],'selection drift')
        check(all(0<=i<int(scenes[key]['count']) for i in excluded),'frame bounds')
        discarded[key]=len(excluded)
    check(sum(int(scenes[k]['count']) for k in assignment['train'])==header['n_archived']==
          header['n']+sum(discarded.values()),'training size')
    meta=dict(model=lock['choice'],parameters=header['parameters'],device=header['device'],train=header['n'],
        omitted=sum(discarded.values()),selected_epoch=selected['epoch'],epochs=len(history),
        fit_seconds=history[-1]['elapsed_s'],peak_mib=max(x['peak_mib'] for x in history),
        validation_frames=header['n_tuning'],export_frames=len(exported['samples']),
        largest_error=exported['max_error'],changed_counts=exported['different_count'],
        checksum=digest(config/'lens.onnx'),lock=digest(HERE/'locked.json'))
    return meta,scenes,discarded


def body_counts(key,band):
    # Frame-body pairs, not independent vehicles. Count every near-aligned
    # lead in the exported candidate field irrespective of depth visibility.
    with gzip.open(SCORES/key/'bodies.csv.gz','rt',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['role']!='0':continue
            z=float(r['z'])
            if z<0 or z>=BANDS[-1] or abs(float(r['x']))>12 or abs(float(r['y']))>=3 or abs(float(r['fz']))<=.75:
                continue
            zone=next(i for i in range(len(BANDS)-1) if BANDS[i]<=z<BANDS[i+1])
            keep=int(r['keep']);pix=int(r['pixels'])
            c=band[zone]
            c.update(total=1,pixels=int(pix>0),accepted=keep,occluded=int(r['occluded']),clipped=int(r['clipped']))
            check(not keep or pix>=66,'impossible label')


def parts(scenes,disc,selected):
    recorded={}
    diag={}
    for log in sorted((WORK/'corpus/audit').glob('*.json')):
        session=read(log)
        used=[k for k in session['sealed'] if k in selected]
        if not used:continue
        for k in used:
            check(k not in recorded,'twice-sealed clip')
            recorded[k]=log.stem
        diag[log.stem]=dict(sealed=used,interrupted=session['interrupted'],sha=digest(log),
                            issues=session['diagnostics'])
    check(set(recorded)==selected,'missing clip from proof')
    comparison={}
    for path in (['first','last','held'] if len(selected)==len(scenes) else ['first','last']):
        for k,a in read(WORK/'contrast'/path/'results.json')['clips'].items():
            check(k not in comparison,'repeat proof')
            comparison[k]=a
    check(set(comparison)==selected,'visibility coverage')
    bands=defaultdict(lambda:defaultdict(Counter))
    records=[]
    for k in sorted(selected):
        item=scenes[k];city=item['city'];split=item['split']
        p=SCORES/k
        stats=read(p/'summary.json')
        ts=list(rows(WORK/'corpus/camera'/k/'mount.csv'))
        timed=list(rows(p/'audit.csv'))
        check(len(ts)==len(timed)==stats['frames']==int(item['count']),'clip length')
        check(all(digest(p/file)==sig for file,sig in stats['files'].items()),'capture audit changed')
        check(sum(int(t['n_keep']) for t in timed)==stats['accepted'],'visible body count')
        control=comparison[k].get('control')
        a=control['counts'] if control else Counter()
        def number(column):return [float(t[column]) for t in timed]
        def high(column):return max(number(column))
        offsets=[float(r['offset']) for r in ts]
        c=stats['counts'];n=stats['frames']
        rec=dict(split=split,city=city,sequence=k,session=recorded[k],frames=n,
            excluded_training=disc.get(k,0),train_used=n-disc[k] if k in disc else 0,
            label_candidates=stats['objects'],visible_boxes=stats['accepted'],kept_tracks=stats['accepted_tracks'],
            cut=c.get('cut',0),hidden=c.get('hidden',0),occluded=c.get('occluded',0),
            max_px=stats['max_pixel_error'],proof_frames=stats['proof_frames'],pixel_support=stats['supported'],
            mask_pixels=stats['examined'],control_changed=a['gt4'],control_area=a['area'],
            shifted_changed=a['offset25'],shifted_area=a['n25'],
            control_no_change=control['no_change'] if control else 0,control_bodies=control['objects'] if control else 0,
            night=n-int(sum(number('day'))),mean_rain=mean(number('rain')),max_rain=high('rain'),max_fog=high('fog'),
            offset_min=min(offsets),offset_max=max(offsets),height=float(ts[0]['height']),pitch=float(ts[0]['pitch']),
            fov=float(ts[0]['fov']),median_gap=stats['median_gap'],max_gap=stats['max_gap'],
            sha_rgb=stats['sha_rgb'],sha_table=digest(p/'summary.json'))
        check(0<=rec['night']<=n and c.get('visible',0)==rec['visible_boxes'],'night or label field')
        records.append(rec)
        body_counts(k,bands[split])
    check(len(set(r['sha_rgb'] for r in records))==len(records),'entire RGB clip duplicated')
    bins=[dict(split=split,from_m=BANDS[i],until_m=BANDS[i+1],**group[i])
          for split,group in sorted(bands.items()) for i in sorted(group)]
    return records,bins,diag


def combine(items):
    def total(k):return sum(v[k] for v in items)
    def rate(k,den):return total(k)/total(den) if total(den) else None
    return dict(clips=len(items),cities=sorted(set(v['city'] for v in items)),
        moved=sum(v['offset_min']<v['offset_max'] for v in items),
        night=total('night'),peak_fog=max(v['max_fog'] for v in items),
        peak_rain=max(v['max_rain'] for v in items),reprojection_px=max(v['max_px'] for v in items),
        pixel_support=rate('pixel_support','mask_pixels'),control_changed=rate('control_changed','control_area'),
        shifted_changed=rate('shifted_changed','shifted_area'),**{k:total(k) for k in
          'frames train_used label_candidates visible_boxes cut hidden occluded proof_frames mask_pixels control_area shifted_area control_bodies control_no_change'.split()})

EVENTS=('frames true predicted matched false missed precision recall f1 total_wape volume_wape bias volume_mae '
        'direction_windows true_window_passages pred_window_passages stock_mae mean_stock queue_mae mean_queue '
        'speed_mae speed_wape time_mae lateral_mae decisions decision_agreement actions action_agreement spurious_actions '
        'wrong_side clear clear_recall occluded occluded_recall large large_recall freight freight_recall no_body_pixels')
IMAGE='ground ap50 focus focus_hit focus_recall contact_mae_px heading_acc'


def evaluations(folder):
    checked=read(folder/'audit.json')
    check(checked['lock']==digest(HERE/'locked.json') and checked['script']==digest(HERE/'review.py'),'review changed')
    outputs=[]
    for tag,proof in checked['checks'].items():
        head=WORK/'evaluation'/tag/'metrics.json'
        check(proof['sha256']==digest(head),'different metrics')
        x=read(head)
        for kind,cl in [('collection',x['combined']),('sequence',x['sequences'])]:
            for name,q in cl.items():
                s=q['summary'];img=q['detection']
                latency=x['total_ms'] if name=='all' else q.get('timing',{})
                out=dict(split=x['split'],trial=tag,level=kind,group=name)
                out.update({k:s[k] for k in EVENTS.split()})
                out.update({k:img[k] for k in IMAGE.split()})
                out.update({k:latency.get(k) for k in ('p50_ms','p95_ms')})
                outputs.append(out)
    return outputs


def execute(dest,development=False):
    training,all_scenes,disc=check_training()
    selected={k for k,s in all_scenes.items() if s['split']!='test' or not development}
    table,bands,diag=parts(all_scenes,disc,selected)
    keys=sorted({v['split'] for v in table})
    splits={k:combine([v for v in table if v['split']==k]) for k in keys}
    check(splits['train']['train_used']==training['train'] and splits['dev']['train_used']==0,'frame split')
    if not development:check(splits['test']['train_used']==0,'holdout in training')
    for k,q in splits.items():print(k,q,flush=True)
    dest.mkdir(parents=True,exist_ok=True)
    tables=[('clips',table),('range',bands)]
    if not development:tables.append(('performance',evaluations(dest)))
    for k,t in tables:
        write_table(dest/(k+'.csv'),t)
    to_json(dest/'corpus.json',dict(fit=training,source=digest(Path(__file__)),diagnostics=diag,
          files={k+'.csv':digest(dest/(k+'.csv')) for k,t in tables},splits=splits,total=combine(table)))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--development',action='store_true')
    a=p.parse_args()
    execute(a.out,a.development)
