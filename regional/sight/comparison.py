"""Build the offline paired-trial viewer from independently verified event times."""
from __future__ import annotations
from collections import Counter
import argparse
import csv
import io
from subsets import NAMES,summary as study_subsets
from road import compile_data,model
from hashlib import sha256
import json
from pathlib import Path
from ballots import verify_runs
from fixed_check import analyze as check_fixed
from paired import pack,PLAN,HERE,ROOT,HEAD,DATA,METHODS,PROFILES,read,ensure,fingerprint,summary,close

OUT=ROOT/'output/Tidal-Comparison.html'
TMP=DATA/'comparison'


def dashboard(pairs,results):
    table=[]
    for method in METHODS:
        p=[r for r in pairs if r['method']==method and r['profile']!='Balanced']
        if not p:continue
        n=summary(p)
        opp=[v['opposite_p95'] for v in p]
        ref=results['methods']['Peaks']['methods'][method] if results else {}
        if ref:
            close(ref['saving'],n['saved'],'official result')
            close(ref['opposite_p95_max'],max(opp),'tail delay')
        table.append(dict(id=method,n=n['n'],gain=n['saved'],swaps=n['swaps'],uses=n['uses'],faster=n['faster'],
                         wait=n['queue_time_saved'],worst=max(opp)-1,band=ref.get('band'),retention=ref.get('retention')))
    return table


def stock_chart(rows,until,required):
    # Published forecast and independent geographic ledger are separate files.
    # The viewer joins them only after both sides have been computed and sealed.
    from stock_trial import paths,FIELDS
    from replicate import rows as records
    source,proof=paths(until)
    truth=proof.with_name('observations.csv')
    if not required and not proof.exists():return None
    scores=read(proof)
    for f in (source,truth,HERE/'stock.py',HERE/'stock_trial.py',HERE/'stock_check.py',PLAN):
        ensure(scores['inputs'][f.name]==fingerprint(f),'inventory check differs '+f.name)
    index={(r['session'],r['index']):r for r in rows}
    observed={(r['session'],r['round'],r['poll'],r['direction']):r for r in records(truth)}
    ensure(len(observed)==2*scores['polls'],'observation ledger')
    count=0
    for f in records(source):
        run=index[f['session'],int(f['round'])]
        item=observed.pop((f['session'],f['round'],f['poll'],f['direction']))
        ensure(item['shutter']==f['shutter'] and f['method']==run['method'] and f['profile']==run['profile'],'clock')
        history=run.setdefault('census',[[],[]])[int(f['direction'])]
        ensure(int(f['poll'])==128*(len(history)+1),'meter step')
        if not f['shutter']:
            history.append(None)
            continue
        n,e,x=(int(item[k]) for k in ('stock','entered','left'))
        ensure(n==e-x,'physical stock mismatch')
        a,b=int(f['incoming']),int(f['outgoing'])
        series=dict(at=float(f['shutter']),q=f['quality'],truth=n,entered=e,left=x,
                    incoming=a,outgoing=b,signed=a-b)
        for name in FIELDS:
            if f[name]:series[name]=float(f[name])
        history.append(series)
        count+=1
    ensure(not observed and count==sum(r['all']['samples'] for r in scores['methods'].values()),
           'missing agreement')
    return dict(rigs=scores['methods'],valid=count,polls=scores['polls'],evidence=fingerprint(proof))


def build(sessions=None):
    trials,audit=pack(sessions)
    timelines,votes=verify_runs(sessions)
    if not sessions:
        ensure(read(HEAD/'ballots.json')==votes,'command reconstruction differs')
        ensure(read(HEAD/'accounting.json')==audit,'accounting differs')
        official=read(HEAD/'results.json')
    else:official=None
    count=len({r['block'] for r in trials})
    fixed=None;subset=None;inventory=None
    if len(trials)==15*count and {r['block'] for r in trials}==set(range(1,count+1)):
        inventory=stock_chart(trials,count,not sessions)
        fixed=check_fixed(count)
        subset,encoded=study_subsets(count)
        if not sessions:
            ensure(fixed==read(HEAD/'fixed_check.json'),'fixed control check')
            ensure(subset==read(HEAD/'subsets.json') and encoded==(HEAD/'subset-ticks.csv').read_bytes(),'subset integrity')
        subset['clock']=[[int(r['block']),r['profile'],int(r['tick']),int(r['width']),int(r['reference']),
                       int(r['usable_mask']),[int(r['target_'+key]) for key in NAMES]]
                       for r in csv.DictReader(io.StringIO(encoded.decode('ascii')))]
        ensure(len(subset['clock'])==subset['trials'],'clock index')
    poses=compile_data(trials)
    if not sessions:ensure(poses==read(HEAD/'road.json'),'visible positions')
    review=dashboard(trials,official)
    seen=set()
    for trial in trials:
        key=tuple(trial[k] for k in ('method','block','profile'))
        trial['ballots']=timelines[trial['session'],trial['index'],trial['method']]
        ensure(key not in seen,'duplicate trial');seen.add(key)
    if not sessions:
        ensure(seen=={(m,i,p) for m in METHODS for i in range(1,6) for p in PROFILES},'missing trial')
    return dict(road=poses['totals'],stock=inventory,articulation=model(),subset=subset,sensitivity=fixed,steps=votes['steps'],complete=not sessions,rounds=len(trials),matrix=fingerprint(PLAN),
                results=fingerprint(HEAD/'results.json') if official else None,
                schedules=len({r['tape'] for r in trials}),overview=review,pairs=trials,
                trips=sum(r['directions'][0]['n']*2 for r in trials),
                swaps=sum(len(r['moves']) for r in trials))


def publish(sessions=None):
    data=build(sessions)
    html=(HERE/'comparison.html').read_text(encoding='utf8')
    ensure(html.count('__TIDAL_MEASUREMENTS__')==1,'template marker')
    stream=json.dumps(data,separators=(',',':'),sort_keys=True,allow_nan=False,ensure_ascii=True).replace('<',r'\u003c')
    payload=html.replace('__TIDAL_MEASUREMENTS__',stream).encode('utf8')
    TMP.mkdir(exist_ok=True,parents=True)
    path=TMP/'preview.html' if sessions else OUT
    path.write_bytes(payload)
    report={k:data[k] for k in ('complete','steps','matrix','results','rounds','trips','swaps','schedules')}
    report.update(road=data['road'],stock=data['stock']['evidence'] if data['stock'] else None,page=fingerprint(path),measurements=sha256(stream.encode('ascii')).hexdigest(),
                  code=fingerprint(Path(__file__)),template=fingerprint(HERE/'comparison.html'))
    file=TMP/('preview.json' if sessions else 'page.json')
    file.write_text(json.dumps(report,sort_keys=True,indent=2)+'\n',encoding='utf8',newline='\n')
    print(path,report['trips'],'completed,',len(payload),'bytes',report['page'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--session',nargs='+',help='Preview in the build folder only')
    publish(p.parse_args().session)
