"""Record the choices before obtaining a single test RGB frame.

The git commit of locked.json is the public audit boundary. There is no
override switch. Use a different dated experiment for future changes.
"""
from __future__ import annotations
from dataclasses import asdict
from pathlib import Path
import argparse
import json
import re
from labels import WORK,inventory
from plan import BASE
from records import check,to_json,digest,rows
from tracking import Settings
from tune import GRID,WIDE,TIE

LOCK=BASE/'locked.json'
SOURCES=('freeze.py protocol.md batches.ps1 batch_qa.py plans/manifest.json freight/plan.json prepare.py labels.py reference.py '
         'frames.py optics.py detect.py boxes.py tracking.py window.py replay.py score.py tune.py worker.py '
         '../graph/records.py ../graph/diagnostics.py model.py train.py learning.py screen.py units.py enrich.py visibility.py export_onnx.py nano.py fast.py').split()


def read(p):return json.loads(p.read_text(encoding='utf8'))


def prove(model):
    check(re.fullmatch('[a-z][a-z0-9]+',model),'unexpected name')
    run=model+'-dev'
    dst=WORK/'tuning'/(run+'-wide')
    tuning=read(dst/'selected.json')
    preds=WORK/'predictions'/run/'run.json'
    data=read(preds)
    check(tuning['cache']==digest(preds) and tuning['run']==run and tuning['wide'] and tuning['tie']==TIE,'development cache')
    opts=list(rows(dst/'grid.csv'))
    check([(float(s['high']),float(s['low'])) for s in opts]==GRID+WIDE,'incomplete tuning grid')
    best=max(float(s['f1']) for s in opts)
    winner=min((s for s in opts if float(s['f1'])>=best-TIE),
               key=lambda s:(float(s['volume_wape']),-float(s['f1']),float(s['stock_mae'])))
    metrics=tuning['development']
    for k in ('f1','volume_wape','high','low','frames','stock_mae','true','predicted','matched'):
        check(metrics[k]==float(winner[k]),'non-winning setting '+k)
    check(tuning['settings']==asdict(Settings(metrics['high'],metrics['low'])),'thresholds')
    roles=inventory()
    check([r['key'] for r in data['captures']]==[k for k,m in roles.items() if m['split']=='dev'],'development only')
    item=dict(settings=tuning['settings'],development=metrics,cache=digest(preds),weights=data['model'],
              selection=digest(dst/'selected.json'),trials=digest(dst/'grid.csv'))
    if model=='nano':
        check(data['model']==digest(WORK/'yolox_nano.onnx') and data['kind']=='nano','baseline')
    else:
        folder=WORK/'models'/model
        ref=read(folder/'setup.json')
        x=read(folder/'export.json')
        check(x['sha']==data['model']==digest(folder/'lens.onnx') and data['kind']=='lens' and
              x['checkpoint']==digest(folder/'best.pt'),'model integrity')
        all_train={k for k,v in roles.items() if v['split']=='train'}
        all_dev={k for k,v in roles.items() if v['split']=='dev'}
        if ref['args']['extra']:
            from enrich import training_clips
            all_train.update(k for k,_ in training_clips(ref['args']['extra']))
        check(set(ref['learning'])==all_train and set(ref['tuning'])==all_dev and not all_train&all_dev,'city leakage')
        for k,v in {**ref['learning'],**ref['tuning']}.items():
            check(digest(WORK/'pack'/k/'index.json')==v,'training input changed')
        item.update(training=digest(folder/'setup.json'),n=ref['n'],export=digest(folder/'export.json'),
                    parameters=ref['parameters'],winner=read(folder/'fit.json')['choice']['epoch'])
    return item


def choose(names):
    # Same rule as the development grid. Wall time is reported separately.
    candidates={k:prove(k) for k in names}
    best=max(v['development']['f1'] for v in candidates.values())
    shortlist=[k for k,v in candidates.items() if v['development']['f1']>=best-TIE]
    def rank(name):
        s=candidates[name]['development']
        return (s['volume_wape'],-s['f1'],s['stock_mae'],name)
    return min(shortlist,key=rank),candidates

def processor(choice,spec,threads):
    # A separate hardware replay can change numerical results, even when
    # model weights and thresholds are identical. Require a complete second
    # pass on the development clips under the surveyed gate before use.
    cpu=WORK/'evaluation'/(choice+'-road')/'metrics.json'
    name=choice+'-dev-npu'
    capture=WORK/'predictions'/name/'run.json'
    npu=WORK/'evaluation'/name/'metrics.json'
    report=read(capture)
    keys=[k for k,m in inventory().items() if m['split']=='dev']
    check(report['device']=='npu' and report['threads']==threads and report['model']==spec['weights'],'NPU setup')
    check([q['key'] for q in report['captures']]==keys and report['code']==
          {k:digest(BASE/k) for k in ('fast.py','detect.py','optics.py','frames.py','replay.py')},'NPU model implementation')
    rows=[]
    for p,h in ((cpu,spec['cache']),(npu,digest(capture))):
        r=read(p)
        check(r['split']=='dev' and r['survey'] and r['parameters']==spec['settings'] and r['outputs']==h,
              'development engine mismatch')
        rows.append(r['combined']['all']['summary'])
    a,b=rows
    check(a['true']==b['true'] and a['frames']==b['frames']==4480,'coverage')
    qualified=(b['f1']>=a['f1']-.01 and b['volume_wape']<=a['volume_wape']+.02 and
               b['wrong_side']<=a['wrong_side']+1)
    check(qualified,'NPU differs from reference')
    return dict(cpu=digest(cpu),npu=digest(npu),captures=digest(capture),summary=b)


def build(names,threads=4,deployment='cpu'):
    check('nano' in names and 'lens01' in names and len(names)==len(set(names)),'candidate set')
    roles=inventory()
    pending=[k for k,m in roles.items() if m['split']=='test']
    expected={m['city'] for k,m in roles.items() if k in pending}
    check(expected=={'crew','dam'} and len(pending)==10 and sum(roles[k]['count'] for k in pending)==8960,'test shape')
    check(not any((WORK/'corpus'/d/k).exists() for k in pending for d in ('camera','score')),'test data already present')
    check(not any(q for k in pending for q in WORK.glob('*/'+k+'/rgb.raw')),'already captured')
    check(not any(WORK.glob('test-crew*')) and not any(WORK.glob('test-dam*')),'started test acquisition')
    choice,candidates=choose(names)
    check(choice!='nano','deployment needs an original model')
    models=list(dict.fromkeys(('nano','lens01',choice)))
    evaluations={}
    for model in models:
        setup=candidates[model]['settings']
        run=model+'-holdout'
        evaluations[run]=dict(cache=run,model=model,params=setup,survey=False)
        if model==choice:
            for suffix,survey,stale in (('stale',False,True),('survey',True,False),('survey-stale',True,True)):
                evaluations[model+'-'+suffix]=dict(cache=run,model=model,params={**setup,'stale':stale},survey=survey)
    for item in evaluations.values():item['device']='cpu'
    hardware={}
    if deployment=='npu':
        hardware=processor(choice,candidates[choice],threads)
        tag=choice+'-npu'
        evaluations[tag]=dict(cache=tag,model=choice,params=candidates[choice]['settings'],survey=True,device='npu')
    return dict(format=1,choice=choice,candidates=candidates,keys=pending,threads=threads,engine='ort',
                deployment=deployment,hardware=hardware,
                source={k:digest(BASE/k) for k in SOURCES},evaluations=evaluations,
                selection='Within 0.005 of peak F1 choose lowest window WAPE, then F1, then stock MAE, then name.',
                primary='All candidate tuning uses Garden. No change after Crew or Dam. Compare Nano, first Lens and selected model. Only the selected model repeats with stale extrinsics, static road width and both.')


def verify_locked():
    state=read(LOCK)
    check(set(state['source'])==set(SOURCES) and all(digest(BASE/f)==h for f,h in state['source'].items()),
          'Optical implementation was changed after selection')
    check([k for k,m in inventory().items() if m['split']=='test']==state['keys'],'Test split changed')
    for name,v in state['candidates'].items():
        path=WORK/'yolox_nano.onnx' if name=='nano' else WORK/'models'/name/'lens.onnx'
        check(digest(path)==v['weights'],'Weights changed '+name)
    return state


def approved(run,cfg,tag,survey=False):
    state=verify_locked()
    check(tag in state['evaluations'],'Unregistered test evaluation')
    row=state['evaluations'][tag]
    check(row['params']==asdict(cfg) and row['cache']==run and row['survey']==survey,'Test configuration drift')
    note=read(WORK/'predictions'/run/'run.json')
    name=row['model']
    needed={'detect.py','optics.py','frames.py','replay.py'}
    if name=='nano':needed.add('nano.py')
    if row['device']=='npu':needed.add('fast.py')
    check(row['device']==note['device'],'Unexpected execution provider')
    check(note['model']==state['candidates'][name]['weights'] and note['threads']==state['threads'] and
          note['kind']==('nano' if name=='nano' else 'lens') and
          note['code']=={k:state['source'][k] for k in needed},'Wrong detector or code')
    check([c['key'] for c in note['captures']]==state['keys'],'Subjects changed')
    return True


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('models',nargs='*')
    p.add_argument('--lock',action='store_true')
    p.add_argument('--threads',type=int,choices=[2,3,4],default=4)
    p.add_argument('--deploy',choices=('npu','cpu'),default='cpu')
    a=p.parse_args()
    if a.models:
        check(not LOCK.exists(),'A selection already exists')
        result=build(a.models,a.threads,a.deploy)
        if a.lock:
            with LOCK.open('x',encoding='ascii',newline='\n') as f:
                json.dump(result,f,sort_keys=True,ensure_ascii=True,indent=2,allow_nan=False)
                f.write('\n')
            check(verify_locked()==result,'Bad lock')
    else:
        check(not a.lock and LOCK.exists(),'Need candidates')
        result=verify_locked()
    print('locked' if LOCK.exists() else 'preview',result['choice'],result['keys'])
    for k,y in result['candidates'].items():
        print(k,'{f1:.5f} {volume_wape:.5f}'.format(**y['development']),y['settings']['high'],y['settings']['low'])
    if LOCK.exists():print('sha256',digest(LOCK))
