"""Retrospective checks. Only run after the game and its observers have stopped."""
from collections import Counter
import json
from pathlib import Path
import shutil
import sys

import numpy as np

CITY=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(CITY/'checks'),str(CITY),str(CITY/'road'),str(CITY/'optics')]
from audit import RUNS,EVID,audit,check,rows,digest,to_json,write_csv
from records import DTYPE,TICKS


def save(p,items):
    if items:
        keys=list(items[0])
        write_csv(p,keys,([row[k] for k in keys] for row in items))


def read(p):
    return json.loads(p.read_bytes())


def conservation(folder,out):
    """Balance the city against life events and the strip against sampled changes.
    Zero segment means unknown. A missing identity is not a completed trip.
    """
    c=list(rows(folder/'census.csv'))
    counts=np.array([int(v['vehicles']) for v in c],dtype=np.int64)
    n=len(c)
    check(n>1 and all(int(v['tick'])==i*TICKS for i,v in enumerate(c)),'Census gap')
    horizon=int((folder/'survey.txt').read_text().splitlines()[1])
    check(horizon==(n-1)*TICKS,'Census horizon')
    latest=int(c[-1]['seen'])
    events={'enter':np.zeros(n,dtype=np.int64),'exit':np.zeros(n,dtype=np.int64)}
    for event in rows(folder/'life.csv'):
        t=int(event['tick'])
        check(0<=t<=horizon and event['kind'] in events,'Life clock or kind')
        events[event['kind']][(t+TICKS-1)//TICKS]+=1
    entered,left=events.values()
    check((np.cumsum(entered-left)==counts).all(),'City stock residual')
    check(np.array_equal(np.cumsum(entered),[int(q['seen']) for q in c]),'City generation coverage')
    terminals=Counter(x['status'] for x in rows(folder/'terminals.csv'))
    check(sum(terminals.values())==latest and terminals['present']==counts[-1],'Terminal balance')
    source=folder/'cars.bin'
    check(source.stat().st_size==int(counts.sum())*DTYPE.itemsize,'Vehicle stream length')
    data=np.memmap(source,mode='r',dtype=DTYPE)
    mask=np.ones(65536,dtype=np.uint8)
    mask[0]=2
    strip=folder/'strip.csv'
    if strip.is_file():
        segments=[int(q['segment']) for q in rows(strip)]
        check(segments and all(0<v<65536 for v in segments),'Strip identifier')
        mask[segments]=3
    # Count identities moving between absent, known outside, unlocated and inside.
    previous=np.zeros(latest+1,dtype=np.uint8)
    now=np.zeros_like(previous)
    prior=cursor=0
    history=[]
    for i,r in enumerate(c):
        end=cursor+int(counts[i])
        snap=data[cursor:end]
        ids=snap['identity']
        check(np.all(snap['t']==i*TICKS) and np.all((ids>0)&(ids<=latest)),'Stream tick or identity')
        now.fill(0)
        now[ids]=mask[snap['segment']]
        check(np.count_nonzero(now)==len(ids),'Repeated sampled identity')
        inside=now==3
        stock=int(np.count_nonzero(inside))
        plus=np.bincount(previous[inside],minlength=4)
        minus=np.bincount(now[previous==3],minlength=4)
        if i==0:
            prior=stock
            plus[:]=minus[:]=0
        residual=stock-prior-int(sum(plus[:3]))+int(sum(minus[:3]))
        check(residual==0,'Strip stock residual')
        history.append(dict(tick=i*TICKS,city=end-cursor,generated=int(entered[i]) if i else 0,
            ended=int(left[i]),strip=stock,appeared=int(plus[0]),from_outside=int(plus[1]),
            from_unknown=int(plus[2]),disappeared=int(minus[0]),to_outside=int(minus[1]),
            to_unknown=int(minus[2]),residual=residual))
        previous,now=now,previous
        prior,cursor=stock,end
    save(out/'balance.csv',history)
    result=dict(sample_ticks=TICKS,intervals=n-1,city_initial=int(counts[0]),city_final=int(counts[-1]),
        generated=int(entered[1:].sum()),ended=int(left.sum()),terminal_states=dict(terminals),
        strip_initial=history[0]['strip'],strip_final=history[-1]['strip'],
        strip_observed=strip.exists(),max_abs_residual=max(abs(x['residual']) for x in history),
        **{k:sum(x[k] for x in history) for k in list(history[0])[5:11]})
    to_json(out/'balance.json',result)
    return result


def street(folder,base):
    from road_set import result
    out=base/'street'/folder.name
    out.mkdir(exist_ok=False,parents=True)
    if (folder/'rail.txt').exists() and (folder/'rail.txt').read_text().strip()=='bow-v4':
        for item in ('lamp-gate.csv','gate.json'):
            p=base/'fixtures'/item
            p.parent.mkdir(exist_ok=True,parents=True)
            if not p.exists():shutil.copyfile(EVID/'fixtures'/item,p)
    account=result(folder,out)
    summary={k:account[k] for k in ('screen_result','completed','original_at_end','rail_contacts',
                                    'linked','opposing_contact_ticks','planned','scanned_to')}
    if account['completed']:
        balance=conservation(folder,out)
        summary['balanced']=balance['intervals']
    # A historical traffic result is never a Day 2 geometry certificate.
    summary['geometry']='unverified'
    return summary


def paired(control,trial,base):
    import times,windows,study
    out=base/'pairs'/(trial.name+'-'+control.name)
    out.mkdir(parents=True,exist_ok=False)
    setup=windows.match(trial,control)
    to_json(out/'setup.json',setup)
    def arm(f):
        table=base/'street'/f.name
        account=read(table/'account.json')
        check(account['completed']==1,'Incomplete pair '+f.name)
        total=study.total(f,read(table/'audit.json'))
        return account,total
    a,before=arm(control)
    b,after=arm(trial)
    check(a['screen_result']=='control' and b['screen_result']!='control','Pair order')
    save(out/'totals.csv',[dict(run=control.name,**before),dict(run=trial.name,**after)])
    row=dict(control=control.name,trial=trial.name,result=b['screen_result'],
             city_pp=round(after['city_pct']-before['city_pct'],5),
             corridor_pp=round(after['corridor_pct']-before['corridor_pct'],5),
             opposite_pp=None,passage_rows=0)
    if (base/'street'/trial.name/'verification.json').exists():
        diff=windows.analyse(trial,control,out,evidence=base)
        times.analyse(trial,control,out,diagnostic=True,evidence=base)
        overall={r['zone']:r['difference_pp'] for r in diff if r['phase']=='all'}
        for zone in ('city','corridor'):
            check(abs(overall[zone]-row[zone+'_pp'])<.00002,'Period vs full-horizon mismatch')
        row['opposite_pp']=overall['opposite']
        row['passage_rows']=sum(1 for _ in rows(out/'passages.csv'))
        proof=read(out/'timing.json')
        check(proof['mechanism_verified']==(row['result']=='passed'),'Pair label differs from timing')
    else:
        check(row['result']!='passed','Missing paired proof')
    to_json(out/'pair.json',row)
    return row


def issue(row,source):
    if not row['usable']:
        if not source:return 'no_result'
        if row['end']-float(source['t'])>28:return 'stale'
        if float(source['gap'])>21:return 'gap'
        if float(source['valid'])<104:return 'short_history'
        return 'invalid_result'
    if row['rgb_vote']==row['ref_vote']:return 'agree'
    if not row['ref_vote']:return 'false_request'
    if not row['rgb_vote']:return 'miss'
    return 'reversed'


def vision_queue(rows_by_side,sources,examples):
    # One vote per site-window. Never substitute a nearby exposure for a missing frame.
    retained={(int(x['block']),int(x['slot']),int(x['frame'])):x for x in examples}
    check(len(retained)==len(examples),'Duplicate retained exposure')
    review=[]
    for a,b in zip(rows_by_side[::2],rows_by_side[1::2],strict=True):
        check(a['side']=='f' and b['side']=='b' and
              all(a[k]==b[k] for k in ('run','block','site','end','ref_vote','rgb_vote','usable')),'Unpaired vote')
        key=(a['block'],a['site'],a['end'])
        shot=sources[key]
        why=issue(a,shot)
        match=None
        if shot:
            check(float(shot['t'])<=key[-1] and int(shot['complete_tick'])<=key[-1],'Future sample')
            match=retained.get((*key[:2],int(shot['frame'])))
            if match:check(abs(float(match['time'])-float(shot['t']))<.0001,'Mismatched sample time')
        get=lambda r: abs(float(r['truth_stock'])-float(r['rgb_stock']))
        review.append(dict(block=a['block'],site=a['site'],end=a['end'],cause=why,
            reference=a['ref_vote'],observed=a['rgb_vote'],age=round(a['end']-float(shot['t']),4) if shot else None,
            frame=int(shot['frame']) if shot else None,exact_rgb=match['source'] if match else '',
            stock_error=round(max(get(a),get(b)),5) if a['usable'] else None))
    priority=['reversed','false_request','miss','no_result','invalid_result','stale','gap','short_history','agree']
    return sorted(review,key=lambda r:(priority.index(r['cause']),-int(bool(r['exact_rgb'])),
                  -(r['stock_error'] or 0),r['block'],r['site'],r['end']))


def camera(folder,base):
    import metrics,score,examples
    out=base/'eyes'/folder.name
    blocks,sites,meta=metrics.analyse(folder)
    to_json(out/'audit.json',meta)
    for file,data in [('blocks',blocks),('sites',sites)]:save(out/(file+'.csv'),data)
    saved=examples.run(folder.name,out=out)
    sources={}
    raw=score.evaluate(folder,sources=sources)
    stats=list(score.summary(raw))
    queue=vision_queue(raw,sources,saved)
    check(len(queue)==len(sources)==sum(r['windows'] for r in stats),'Lost camera samples')
    save(out/'accuracy.csv',stats)
    save(out/'windows.csv',raw)
    save(out/'review.csv',queue)
    issues=Counter(r['cause'] for r in queue)
    selected={}
    # Preserve every decision. Select at most one exact frame for each site and cause.
    for r in queue:
        if r['cause']!='agree' and r['exact_rgb']:
            selected.setdefault((r['site'],r['cause']),r)
    for r in selected.values():
        src=folder/"site-{block}-{site}-{frame}.rgb".format(**r)
        check(digest(src)==r['exact_rgb'],'Source frame changed')
        rpath=out/'frames'/src.name
        rpath.parent.mkdir(exist_ok=True)
        if not rpath.exists():shutil.copyfile(src,rpath)
        check(digest(rpath)==r['exact_rgb'],'Frame copy')
    if selected:save(out/'selected.csv',list(selected.values()))
    # The early RGB witnesses often precede scored windows. Keep those separate.
    by_site=Counter((r['block'],r['site']) for r in queue if r['cause']!='agree')
    available=sorted((r for r in saved if by_site[r['block'],r['slot']] or not r['scene_detail']),
            key=lambda r:(r['scene_detail'],-by_site[r['block'],r['slot']],r['block'],r['slot'],r['frame']))
    context={}
    for r in available:
        key=r['block'],r['slot']
        context.setdefault(key,dict(**r,flagged_windows=by_site[key],role='context_only'))
    save(out/'context_only.csv',list(context.values()))
    rep=dict(blocks=len(blocks),windows=len(queue),retained=len(saved),by_cause=dict(issues),
             selected=len(selected),context_only=len(context),missing_rgb_for_flags=sum(
             r['cause']!='agree' and not r['exact_rgb'] for r in queue))
    to_json(out/'summary.json',rep)
    return rep


def depth_selection(folder,base):
    """One worst exact overcount and undercount per camera, with all rows retained."""
    import depth_ledger,miss
    name=folder.name
    archive=EVID/'depth'/name
    destination=base/'depth'/name
    depth_ledger.verify(archive)
    frames=list(rows(archive/'frames.csv'))
    ranked=sorted((f for f in frames if int(f['stock_delta'])),key=lambda f:(
        -abs(int(f['stock_delta'])),-int(f['ground']),int(f['site']),int(f['frame'])))
    chosen={}
    for f in ranked:
        check(int(f['observations'])-int(f['ground'])==int(f['stock_delta']),'Wrong error polarity')
        kind='under' if int(f['stock_delta'])<0 else 'over'
        chosen.setdefault((int(f['site']),kind),f)
    save(destination/'frames.csv',frames)
    selected=[]
    for (site,kind),entry in chosen.items():
        path=miss.copy_example(name,chosen=entry,out=destination/f'site-{site}-{kind}')
        selected.append(dict(**entry,error=kind,path=path.relative_to(destination).as_posix(),sha256=digest(path)))
    save(destination/'selected.csv',selected)
    result=dict(frames=len(frames),count_mismatches=len(ranked),selected=len(selected))
    to_json(destination/'summary.json',result)
    return result


def verify_frozen(base,meta):
    """Compare against published values only after independent regeneration."""
    proof=Counter()
    def identical(p,q):
        check(digest(p)==digest(q),'Published mismatch '+q.relative_to(EVID).as_posix())
    attempts={r['run']:r for r in rows(EVID/'street/attempts.csv')}
    published={r['trial']:r for r in rows(EVID/'street/study.csv')}
    for name,item in meta['runs'].items():
        if item['mode']=='Street' and name in attempts:
            data=read(base/'street'/name/'account.json')
            actual={k:('' if v is None else str(v)) for k,v in data.items()}
            different={k for k in actual.keys()|attempts[name].keys() if actual.get(k)!=attempts[name].get(k)}
            check(not different,'Attempt '+name+' changed '+str(different))
            audit_old=read(EVID/'street'/name/'audit.json')['files']
            audit_new=read(base/'street'/name/'audit.json')['files']
            check(all(audit_new.get(k)==v for k,v in audit_old.items()),'Source changed '+name)
            proof['street_rows']+=1
            proof['raw_hashes']+=len(audit_old)
        if item['mode']=='Camera':
            for table in ('blocks','accuracy','sites'):
                p=table+'.csv'
                reference=[r for r in rows(EVID/'eyes'/p) if r['run']==name]
                if reference:
                    actual=list(rows(base/'eyes'/name/p))
                    check(reference==actual,'Camera '+name+' differs in '+table)
                    proof[table+'_rows']+=len(actual)
        if 'balanced' in item:
            mode='street' if item['mode']=='Street' else 'base'
            path=base/mode/name
            history=list(rows(path/'balance.csv'))
            b=read(path/'balance.json')
            check(len(history)==b['intervals']+1==item['balanced']+1 and int(history[0]['tick'])==0,'Balance duration')
            for a,z in zip(history,history[1:]):
                check(int(z['tick'])-int(a['tick'])==TICKS and
                      int(z['city'])-int(a['city'])==int(z['generated'])-int(z['ended']),'City residual')
                added=sum(int(z[k]) for k in ('from_outside','appeared','from_unknown'))
                removed=sum(int(z[k]) for k in ('to_outside','disappeared','to_unknown'))
                check(int(z['strip'])-int(a['strip'])==added-removed and not int(z['residual']),'Strip residual')
            proof['intervals']+=len(history)-1
    for r in meta['pairs']:
        a,b=r['control'],r['trial']
        key=b+'-'+a
        if (a,b)==('quietB','quietC'):
            identical(base/'pairs'/key/'paired.csv',EVID/'aa/paired.csv')
            proof['baseline_pairs']+=1
        if b in published and a==published[b]['control']:
            old=published[b]
            check(r['result']==old['result'] and all(float(old[k])==r[k] for k in
                  ('city_pp','corridor_pp')),'Changed published comparison '+key)
            for f in ('differences.csv','samples.csv','passages.csv','travel.csv'):
                identical(base/'pairs'/key/f,EVID/'street'/key/f)
                proof['paired_tables']+=1
    for name,res in meta['depth'].items():
        path=base/'depth'/name
        check(list(rows(EVID/'depth'/name/'frames.csv'))==list(rows(path/'frames.csv')),'Changed depth frames')
        selected=list(rows(path/'selected.csv')) if res['selected'] else []
        check(len(selected)==res['selected'] and all(digest(path/r['path'])==r['sha256'] for r in selected),
              'Selected frame changed')
        proof['exact_frames']+=len(selected)
    return dict(proof)


def recheck(base):
    """Recheck derived ledgers without reopening raw game streams or invoking a launcher."""
    from launch_batch import plan
    from batch import alerts
    info=read(base/'summary.json')
    check(info['state']=='checked' and info['mode']=='replay' and not info['errors'],'Unfinished replay')
    jobs,pairs,depth=plan(base/'plan.json','replay')
    check(list(info['runs'])==list(jobs) and list(info['depth'])==depth,'Missing replay job')
    check(pairs==[(r['control'],r['trial']) for r in info['pairs']],'Missing comparison')
    for key,r in info['runs'].items():
        check(key==r['run'] and r['muted']==r['restored']>0 and r['desktop']>0,'Incomplete isolation')
        if r['mode']=='Street':
            account=read(base/'street'/key/'account.json')
            check(all(r[k]==account[k] for k in ('screen_result','completed','rail_contacts','opposing_contact_ticks',
                  'linked','scanned_to','planned','original_at_end')),'Changed outcome '+key)
    check(info['metrics']['balanced_intervals']==sum(r.get('balanced',0) for r in info['runs'].values()),
          'Incomplete balances')
    proof=verify_frozen(base,info)
    check(info.get('independent_check',proof)==proof,'Different replay coverage')
    flags=alerts(info,base)
    if (base/'exceptions.csv').exists():
        check(list(rows(base/'exceptions.csv'))==[{k:'' if v is None else str(v) for k,v in r.items()} for r in flags],'Failure ledger changed')
    return {**proof,'flagged':len(flags)}


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser(description='Compare completed batch ledgers with Day 1 evidence')
    cli.add_argument('directory',type=Path)
    print(json.dumps(recheck(cli.parse_args().directory)))
