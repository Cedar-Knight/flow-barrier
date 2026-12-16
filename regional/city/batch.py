"""One foreground command per batch. Default review never starts Cities: Skylines."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
from datetime import datetime,timezone
from pathlib import Path
import subprocess
import sys
import time
import traceback

sys.path.insert(0,str(Path(__file__).resolve().parent/'checks'))
from launch_batch import CITY,ROOT,RUNS,OPS,FLAGS,plan,status,launch,require


def report(folder,data):
    tmp=folder/'summary.tmp'
    tmp.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')
    tmp.replace(folder/'summary.json')


def review(out,regress):
    from delivery import review as verify,incident_frames
    env=dict(os.environ,OPENBLAS_NUM_THREADS='1')
    tasks=[('ledger',[sys.executable,'-I','-B',str(CITY/'checks/recompute.py'),'--media'])]
    if regress:
        modules=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules'
        if modules.is_dir():env.setdefault('NODE_PATH',str(modules))
        tasks.extend([('unit',[sys.executable,'-B','-m','unittest','discover','-s','regional/city/checks','-p','test_*.py']),
                      ('playback',['node',str(CITY/'checks/test_page.cjs')])])
    errors=[]
    for label,args in tasks:
        with (out/(label+'.log')).open('xb') as log:
            try:
                subprocess.run(args,check=True,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,
                               cwd=ROOT,env=env,timeout=600,creationflags=FLAGS)
            except (subprocess.SubprocessError,OSError) as exc:
                errors.append(label+': '+str(exc))
    result=verify()
    result['contacts']=incident_frames(out)
    require(not errors,' | '.join(errors))
    result['checks']=[name for name,_ in tasks]+['archive','player','links']
    return result


def recover_archived(folder):
    """Only recorded Day 1 incomplete street probes may enter the refusal ledger."""
    if folder.name not in ('street05','street08'):return False
    from batch_metrics import digest,read,EVID
    recorded=EVID/'street'/folder.name
    return (read(recorded/'account.json')['screen_result']=='truncated' and
            read(recorded/'audit.json')['files']['survey.log']==digest(folder/'survey.log'))


def analyse(folder,out,live):
    from batch_metrics import street,camera,conservation,audit,to_json
    from audit import isolation,sound
    mode,_,player=(folder/'lab.txt').read_text().splitlines()[:3]
    original=isolation(folder)
    mute=sound(folder)
    if live:
        require(mute['process_exit_confirmed_before_restore'] and mute['notification_monitor'],
                'Mute not confirmed through exit. Stop and inspect sound.csv.')
    truncated=not live and recover_archived(folder)
    if not truncated:status(folder)
    if mode=='Street':
        result=street(folder,out)
        require((not result['completed'])==truncated,'Unexpected completion status')
    elif mode=='Camera':
        result=camera(folder,out)
    else:
        require(mode in ('Base','Clock'),'Unsupported survey mode '+mode)
        proof=audit(folder)
        target=out/'base'/folder.name
        to_json(target/'audit.json',proof)
        result=dict(ticks=proof['end'] if mode=='Base' else proof['last']['tick'])
        if mode=='Base':result['balanced']=conservation(folder,target)['intervals']
    return dict(run=folder.name,mode=mode,player=player,muted=mute['sessions'],restored=mute['restored'],
                through_exit=mute['process_exit_confirmed_before_restore'],desktop=original['checks'],**result)


def match(a,b,out,info):
    from batch_metrics import read,paired,to_json
    from audit import compare
    mode=info[a]['mode']
    require(mode==info[b]['mode'],'Different comparison modes')
    if mode=='Street':return paired(RUNS/a,RUNS/b,out)
    require(mode=='Base','Expected base or street comparison')
    dest=out/'pairs'/(b+'-'+a)
    proofs=[read(out/'base'/k/'audit.json') for k in (a,b)]
    summary=compare(*proofs,dest)
    to_json(dest/'summary.json',summary)
    return dict(control=a,trial=b,result='baseline',points=summary['points'])


def alerts(data,folder=None):
    """Report research failures even when the validation process ran correctly."""
    flagged=[]
    for key,r in data['runs'].items():
        status=r.get('screen_result')
        if status in ('control','passed',None):continue
        n=r.get('rail_contacts')
        ticks=0 if n==0 else None
        if n and folder is not None:
            import csv
            with (folder/'street'/key/'rail_contacts.csv').open(encoding='utf-8-sig') as f:
                episodes=list(csv.DictReader(f))
            occupied=set()
            observations=0
            for episode in episodes:
                span=range(int(episode['begin']),int(episode['end'])+1)
                require(len(span)==int(episode['samples']),'Discontinuous contact episode '+key)
                occupied.update(span)
                observations+=len(span)
            require(observations==n,'Contact count mismatch '+key)
            ticks=len(occupied)
        flagged.append(dict(run=key,reason=status,rail_vehicle_samples=n,distinct_rail_ticks=ticks,
                            opposing_pair_samples=r.get('opposing_contact_ticks'),
                            proof='street/'+key+'/account.json'))
    return sorted(flagged,key=lambda r:(-(r['rail_vehicle_samples'] or 0),-(r['opposing_pair_samples'] or 0),r['run']))


def execute(mode,path,out,data):
    frozen=out/'plan.json'
    frozen.write_bytes(path.read_bytes())
    jobs,pairs,depth=plan(frozen,mode)
    info=data['runs']={}
    comparisons=data['pairs']=[]
    samples=data['depth']={}
    errors=data['errors']=[]
    live=mode=='run'
    def step(key,fn):
        data['current']=key
        report(out,data)
        try:
            return fn()
        except Exception as exc:
            traceback.print_exc()
            message=str(exc)[:360]
            if live and key.startswith('survey '):
                folder=RUNS/key.split()[-1]
                if folder.exists():
                    try:
                        from audit import sound,isolation
                        isolation(folder)
                        require(sound(folder)['process_exit_confirmed_before_restore'],'Early release')
                    except Exception as guard:
                        message='Audio or desktop guard unconfirmed: '+str(guard)[:140]+' / '+message
            errors.append(dict(stage=key,error=message))
            if live:raise
        finally:
            data.pop('current')
            report(out,data)

    def run_one(k,params):
        start=time.monotonic()
        if mode=='compile' or live:launch(k,params,out,mode=='compile')
        res={'compiled':True} if mode=='compile' else analyse(RUNS/k,out,live)
        res['elapsed_s']=round(time.monotonic()-start,3)
        return res

    for key,params in jobs.items():
        item=step('survey '+key,lambda:run_one(key,params))
        if item:
            info[key]=item
            report(out,data)
            if live and item.get('mode')=='Street':
                require(item['original_at_end'] and not item['rail_contacts'] and not item['opposing_contact_ticks'],
                        'Review end state or contact before continuing')
    if mode=='compile':
        data['configured_pairs']=len(pairs)
        return
    from batch_metrics import depth_selection,save
    for a,b in pairs:
        if a not in info or b not in info:
            errors.append(dict(stage=a+' / '+b,error='Unvalidated comparison arm'))
            continue
        row=step('pair '+a+' / '+b,lambda:match(a,b,out,info))
        if row:comparisons.append(row)
    for key in depth:
        entry=step('depth '+key,lambda:depth_selection(RUNS/key,out))
        if entry:samples[key]=entry
    for kind in ('baseline','street'):
        save(out/(kind+'.csv'),[r for r in comparisons if (r['result']=='baseline')==(kind=='baseline')])
    save(out/'exceptions.csv',alerts(data,out))
    data['metrics']=dict(balanced_intervals=sum(r.get('balanced',0) for r in info.values()),
        audio_sessions=sum(r['muted'] for r in info.values()),completed=sum(bool(r.get('completed',1)) for r in info.values()),
        camera_windows=sum(r.get('windows',0) for r in info.values()),
        exact_depth_samples=sum(r['selected'] for r in samples.values()),
        depth_mismatches=sum(r['count_mismatches'] for r in samples.values()))
    if mode=='replay':
        from batch_metrics import verify_frozen
        proof=step('compare archived results',lambda:verify_frozen(out,data))
        if proof is not None:data['independent_check']=proof


@contextlib.contextmanager
def serial_launch(mode):
    if mode not in ('run','compile'):
        yield
        return
    lock=OPS/'launch.lock'
    with lock.open('x',encoding='ascii') as f:
        try:
            f.write(str(os.getpid()))
            f.flush()
            yield
        finally:
            f.close()
            lock.unlink()


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',nargs='?',choices=('review','regression','replay','compile','run'),default='review')
    cli.add_argument('plan',nargs='?',type=Path)
    cli.add_argument('--live',action='store_true',help='Explicit opt-in for a new guarded simulation')
    opt=cli.parse_args()
    if (opt.mode=='run')!=opt.live:cli.error('New launches require both run and --live')
    if (opt.mode in ('run','replay','compile'))!=(opt.plan is not None):cli.error('Supply a plan for replay, compile or run only')
    out=OPS/(opt.mode+'-'+str(time.time_ns()))
    out.mkdir(exist_ok=False,parents=True)
    start=time.monotonic()
    meta=dict(mode=opt.mode,begin=datetime.now(timezone.utc).isoformat(timespec='milliseconds'),state='running')
    report(out,meta)
    with (out/'details.log').open('x',encoding='utf8',buffering=1) as log,contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
        try:
            if not opt.plan:meta['quality']=review(out,opt.mode=='regression')
            else:
                with serial_launch(opt.mode):execute(opt.mode,opt.plan,out,meta)
            meta['state']='error' if meta.get('errors') else 'checked'
        except Exception as exc:
            traceback.print_exc()
            meta['state']='error'
            meta['error']=str(exc)[:360]
        finally:
            meta['finish']=datetime.now(timezone.utc).isoformat(timespec='milliseconds')
            meta['seconds']=round(time.monotonic()-start,3)
            report(out,meta)
    detail=(meta.get('errors') or [None])[0] or meta.get('error')
    if detail:summary=f"{len(meta.get('errors', [])) or 1} errors, first: {detail}"
    elif 'quality' in meta:
        q=meta['quality']
        summary=f"{q['completed']}/{q['attempts']} complete, {q['passed']}/{q['paired']} pairs passed, {q['archive']['files']} files, {q['contacts']['episodes']} contact episodes"
    elif opt.mode=='compile':summary=f"{len(meta['runs'])} builds, {meta['configured_pairs']} configured pairs, no launch"
    else:
        flags=alerts(meta)
        worst=[r['run']+':'+r['reason'] for r in flags[:3]]
        summary=f"{len(meta['runs'])} runs, {len(meta['pairs'])} pairs, {len(flags)} flagged "+', '.join(worst)
        if 'metrics' in meta:summary+=' '+json.dumps(meta['metrics'],separators=(',',':'))
    print(f"{meta['state']} {meta['seconds']}s {summary}\n{out/'summary.json'}")
    return int(meta['state']!='checked')


if __name__=='__main__':raise SystemExit(main())
