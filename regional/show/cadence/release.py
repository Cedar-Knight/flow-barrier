"""Compare the repeated twelve cells to the preserved two-station pilot.

Use the same vehicle schedules for the two experiments, even though the
engine instantiates its cars on slightly different ticks. Distinguish a
replayed recommendation from an observed closed-loop change.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys
from generate import ROOT,BASE,WORK,RENEWED,SHOW,HERE,sha
sys.path.insert(0,str(ROOT))
from regional.show.verify import check,check_session,load
from regional.graph.diagnostics import inspect_log

EVIDENCE=HERE/'evidence'


def record(item):
    return json.dumps(item,indent=2,sort_keys=True,allow_nan=False)+'\n'


def save(path,content):
    if path.is_file():
        check(path.read_bytes()==content.encode('ascii'),'existing output differs '+str(path))
    else:
        with path.open('x',encoding='ascii',newline='\n') as f:f.write(content)


def demand(data):
    return sorted((v['id'],v['request'],v['direction'],v['model']) for v in data['trips'] if v['policy']=='fixed')


def combine(series):
    def totals(method,k):return sum(r[method][k] for r in series)
    def gain(k):return totals('fixed',k)-totals('tidal',k)
    n=totals('fixed','trips')
    check(n==totals('tidal','trips') and gain('total_frames')==gain('entry_frames')+gain('road_frames'),'totals')
    answer=dict(pairs=len(series),n_per_arm=n,swaps=totals('tidal','swaps'),uses=totals('tidal','borrowed'),
         fixed=totals('fixed','total_frames'),adaptive=totals('tidal','total_frames'),
         saved=gain('total_frames')/totals('fixed','total_frames'),
         entry_frames_saved_per_trip=gain('entry_frames')/n,road_frames_saved_per_trip=gain('road_frames')/n,
         fixed_peak=totals('fixed','peak_waiting')/len(series),adaptive_peak=totals('tidal','peak_waiting')/len(series))
    if all(r['setup']['profile']!='Balanced' for r in series):
        def opposite(method):
            return sum(r[method]['out_frames' if r['setup']['profile']=='Morning' else 'in_frames'] for r in series)
        answer.update(opposite_change=opposite('tidal')/opposite('fixed')-1)
    return answer


def trial(fresh=False):
    build=RENEWED if fresh else BASE
    evidence=EVIDENCE/'repeat' if fresh else EVIDENCE
    meta=json.loads((evidence/'results.json').read_text(encoding='utf8'))
    check(meta['manifest']==sha(build/'sources.json') and meta['velocity']==sha(evidence/'velocity.csv'),'changed evidence')
    source=build/'build/regional/show'/meta['source']
    baselines={}
    for k,r in meta['runs'].items():
        folder=source/k
        check(r['record']=={p.name:sha(p) for p in folder.glob('*.csv')},'changed reading')
        earlier=load(SHOW/'evidence/factor04'/k)
        repeat=load(folder)
        check(earlier['setup']==repeat['setup'] and demand(earlier)==demand(repeat),'different demand or setup')
        fix,tidal=earlier['result']
        baselines[k]=dict(setup=earlier['setup'][0],fixed=fix,tidal=tidal)
    sensors=Counter()
    cadence=Counter()
    for row in meta['runs'].values():
        sensors.update({k:row[k] for k in ('stations','samples','old_slow','corrected_slow','false_stops','missed_stops','rows','changed_votes','ticks')})
        cadence.update(row['period'])
    groups={}
    for regime,allrows in (('two_zero',baselines),('two_one',meta['runs'])):
        groups[regime]={}
        for policy in ('Pair','Entry'):
            for system in ('Spine','Truck'):
                items=[x for x in allrows.values() if x['setup']['mechanism']==system and x['setup']['policy']==policy]
                check(len(items)==3,'incomplete combination')
                groups[regime][policy+'_'+system]={'peak':combine([x for x in items if x['setup']['profile']!='Balanced']),
                    **{x['setup']['profile']:combine([x]) for x in items}}
    qc=dict(inspect_log(source))
    return dict(cadence=dict(cadence),measurements=dict(sensors),groups=groups,
        results_sha256=sha(evidence/'results.json'),test_assembly=meta['assembly'],diagnostics=qc)


def certify(tag):
    metrics=trial()
    newer=trial(True)
    metrics['fresh_rule']=newer
    metrics['incident']=sha(EVIDENCE/'regression.json')
    path=RENEWED/'build/regional/show'
    archive=ROOT/'output/Tidal-Regional-2.1.1.zip'
    package=path/'unpacked/regional/show'
    dll=package/'TidalBarrier.dll'
    issued,=[p for p in (path/tag).iterdir() if p.is_dir()]
    retail,=check_session(issued)
    with (issued/'build-id.csv').open(encoding='utf-8-sig',newline='') as f:stamps=list(csv.DictReader(f))
    check(stamps[0]['mode']=='Release' and stamps[0]['sha256'].lower()==sha(dll)==sha(path/'Release/TidalBarrier.dll'),
          'retail binary changed')
    check(all(sha(RENEWED/r['name'])==r['sha256'].lower() for r in stamps if r['name'].startswith('regional/')),
          'retail source discrepancy')
    check(sha(package/'Launch.ps1')==sha(SHOW/'Launch.ps1') and sha(package/'Install.ps1')==sha(SHOW/'Install.ps1'),
          'unexpected launcher')
    check(retail['setup'][0]['policy']=='Pair' and retail['setup'][0]['mechanism']=='Spine' and
          len(retail['changes'])==2,'missing retail exercise')
    qc=dict(inspect_log(issued))
    for log in (qc,metrics['diagnostics'],newer['diagnostics']):
        check(not any(log['before_shutdown'][k] for k in ('exceptions','simulation_errors','road_path_errors')),
              'review dedicated session diagnostics')
    metrics.update(retail=dict(tag=tag,build=sha(issued/'build-id.csv'),setup=retail['setup'][0],actual=retail['result'],
        files={p.name:sha(p) for p in issued.glob('run-*/*.csv')},diagnostics=qc))
    save(EVIDENCE/'comparison.json',record(metrics))
    manifest=dict(version='2.1.1.0',package=sha(archive),assembly=sha(dll),
                  summary=sha(EVIDENCE/'comparison.json'),correction=sha(HERE/'generate.py'))
    save(HERE/'release.json',record(manifest))
    print(record(manifest))
    print('new station reading',metrics['measurements'])
    for engine,rows in (('2.0',metrics['groups']['two_zero']),('2.1',metrics['groups']['two_one']),
                        ('2.1.1',newer['groups']['two_one'])):
        for name,terms in rows.items():
            print(engine,name,'{saved:.3%} / opposite {opposite_change:.3%}'.format(**terms['peak']))


if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--retail',default='shipped211')
    certify(arg.parse_args().retail)
