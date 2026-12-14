"""Collect audited demo trials. Only the complete, matched factorial enters comparisons."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

from verify import ROOT, check, check_session
from regional.graph.diagnostics import inspect_log

BUNDLE = Path(__file__).resolve().parent / 'evidence'
WORK = ROOT / 'build/regional/show'
FILES = ('session.log', 'options.txt','build-id.csv', 'suite.txt', 'compare.txt', 'record.txt',
         'fault.txt','test-menu.txt','frames.csv','autoplay.txt')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(path, rows):
    with path.open('w', encoding='ascii', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def collect(path, target):
    records = check_session(path)
    target.mkdir()
    files = [path/name for name in FILES if (path/name).is_file()] + sorted(path.glob('run-*/*.csv'))
    for f in files:
        dest = target / f.relative_to(path)
        dest.parent.mkdir(exist_ok=True)
        data = f.read_bytes()
        check(not re.search(rb'[A-Za-z]:[\\/]', data), 'local path in evidence')
        dest.write_bytes(data)
    diagnostics = []
    raw_sha = digest(path/'player.log')
    game_log = (path/'player.log').read_text(encoding='utf8', errors='replace')
    check('Simulation terminated' in game_log, 'game is still running')
    for phase,fields in inspect_log(path):
        if phase == 'before_shutdown':
            check(not any(fields[k] for k in list(fields)[:5]), 'review engine diagnostics')
        diagnostics.append(dict(phase=phase, **fields, log_sha256=raw_sha))
    table(target/'diagnostics.csv', diagnostics)
    return records


def check_build(session):
    with (session/'build-id.csv').open(encoding='ascii', newline='') as f:
        stamped = list(csv.DictReader(f))
    mode = stamped[0]['mode']
    check(mode in ('Release','Test') and stamped[0]['name']=='TidalBarrier.dll', 'missing assembly')
    code = {p.relative_to(ROOT).as_posix() for p in (ROOT/'regional/show/src').glob('*.cs')}
    code.add('regional/control/Policy.cs')
    if mode == 'Test':
        code.update('regional/show/dev/'+n+'.cs' for n in ('Playback','MenuSmoke'))
    check({item['name'] for item in stamped[1:] if item['mode'] == mode} == code, 'unexpected software')
    for row in stamped:
        if row['name'] in code:
            check(digest(ROOT/row['name'])==row['sha256'].lower(), 'source changed since trial '+row['name'])
    return mode


def data_rows(path, records):
    mode = check_build(path)
    role = 'factorial' if (path/'compare.txt').exists() else 'release' if mode == 'Release' else (
        'film' if (path/'record.txt').exists() else 'outage' if (path/'fault.txt').exists() else
        'menu' if (path/'test-menu.txt').exists() else 'interaction')
    if role == 'menu':
        log = (path/'session.log').read_text(encoding='utf8')
        check('MENU button' in log and 'fromMenu=True' in log, 'menu path')
    for record in records:
        cfg, = record['setup']
        env, = record['envelope']
        a,b = record['result']
        n = a['trips']
        results = dict(session=path.name, role=role, round=cfg['round'], profile=a['profile'],
                       control=cfg['policy'], device=cfg['mechanism'], trips_per_arm=n,
                       switches=b['swaps'], borrowed=b['borrowed'], transfer=cfg['transfer'],
                       first_gate=env['first_transition'], return_gate=env['last_transition'],
                       min_margin=env['minimum_side_margin'] if cfg['mechanism']=='Spine' else '',
                       missing_scans=sum(r['stage']=='unknown' for r in record['interlock']),
                       divergent_votes=sum(v['west']!=v['east'] for v in record['votes']))
        for key,group in zip(('fixed','tidal'),(a,b)):
            results[key+'_frames'] = group['total_frames']
            results[key+'_entry'] = group['entry_frames']
            results[key+'_road'] = group['road_frames']
            results[key+'_peak'] = group['peak_waiting']
            results[key+'_in'] = group['in_frames']
            results[key+'_out'] = group['out_frames']
            results[key+'_mean'] = round(group['total_frames']/n,3)
            results[key+'_slots'] = group['gap_checks']
            results[key+'_min_gap'] = group['min_gap']
            for d,name in enumerate(('in','out')):
                elapsed = [r['finish'] - r['request'] for r in record['trips']
                           if r['direction']==d and r['policy']==key]
                results[f'{key}_{name}_p95'] = sorted(elapsed)[math.ceil(.95*len(elapsed))-1]
        results['gain_pct'] = round(100*(a['total_frames']-b['total_frames'])/a['total_frames'],5)
        results['vehicles'] = 2*n
        results['confirmed_poses'] = len(record['motion'])
        results['checked_frames'] = len(record['interlock'])
        results['samples'] = len(record['stations'])
        yield results


def cells(rows):
    groups = defaultdict(list)
    for row in rows:
        if row['role'] != 'factorial':
            continue
        groups[row['control'], row['device']].append(row)
    check(len(groups)==4, 'missing cell')
    for (p,m), trials in groups.items():
        pair = [r for r in trials if r['profile']!='Balanced']
        balanced = [r for r in trials if r['profile']=='Balanced']
        check(len(pair)==2*len(balanced)>0, 'factorial balance')
        def total(k):
            return sum(r[k] for r in pair)
        n = total('trips_per_arm')
        def reverse(r,arm):
            return r[arm+('_out' if r['profile']=='Morning' else '_in')]
        delay = total('fixed_frames')-total('tidal_frames')
        yield dict(control=p, device=m, peaks=len(pair), trips_per_arm=n,
                   fixed_mean=round(total('fixed_frames')/n,3), tidal_mean=round(total('tidal_frames')/n,3),
                   gain_pct=round(100*delay/total('fixed_frames'),4),
                   entry_delta=round((total('tidal_entry')-total('fixed_entry'))/n,3),
                   road_delta=round((total('tidal_road')-total('fixed_road'))/n,3),
                   reverse_pct=round(100*(sum(reverse(r,'tidal') for r in pair)/
                               sum(reverse(r,'fixed') for r in pair)-1),4),
                   fixed_peak_mean=mean(r['fixed_peak'] for r in pair),
                   tidal_peak_mean=mean(r['tidal_peak'] for r in pair),
                   borrowed=total('borrowed'), motion_frames=trials[0]['transfer'],
                   mean_closed=mean(r[k] for r in pair for k in ('first_gate','return_gate')),
                   balanced_gain_pct=round(mean(r['gain_pct'] for r in balanced),4),
                   balanced_reversals=sum(r['switches'] for r in balanced))


def fingerprints(base):
    return {p.relative_to(base).as_posix():digest(p) for p in sorted(base.rglob('*'))
            if p.is_file() and p != base/'manifest.json'}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('sessions', nargs='*', help='optional alias=work/path under build/regional/show')
    ap.add_argument('--out', type=Path, default=BUNDLE)
    ap.add_argument('--film',type=Path,help='verified film metadata and stills')
    args = ap.parse_args()
    target = args.out
    if args.sessions:
        target.mkdir(parents=True,exist_ok=False)
        for spec in args.sessions:
            name, _, src = spec.partition('=')
            check(re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_-]*', name), 'session name')
            collect(WORK/(src or name),target/name)
        rows = [row for p in sorted(target.iterdir()) if p.is_dir()
                for row in data_rows(p, check_session(p))]
        if args.film:
            meta=args.film/'movie.json'
            info=json.loads(meta.read_text(encoding='ascii'))
            for src in info['sources']:
                check(digest(target/src['session']/'frames.csv')==src['table_sha256'], 'mixed recording')
            (target/meta.name).write_bytes(meta.read_bytes())
            for key,v in info['stills'].items():
                image=args.film/(key+'.png')
                check(digest(image)==v['sha256'], 'wrong video still')
                (target/image.name).write_bytes(image.read_bytes())
        table(target/'rounds.csv', rows)
        groups = list(cells(rows))
        table(target/'factorial.csv', groups)
        manifest = dict(files=fingerprints(target), completed=len(rows),
                        arm_trips=sum(r['vehicles'] for r in rows),
                        total_reversals=sum(r['switches'] for r in rows),
                        factorial_trips=sum(r['vehicles'] for r in rows if r['role']=='factorial'))
        (target/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='ascii', newline='\n')
    saved = json.loads((target/'manifest.json').read_text(encoding='ascii'))
    check(fingerprints(target)==saved['files'], 'package was changed')
    rows = [row for p in sorted(target.iterdir()) if p.is_dir() for row in data_rows(p, check_session(p))]
    check(len(rows)==saved['completed'] and sum(r['vehicles'] for r in rows)==saved['arm_trips'] and
          sum(r['switches'] for r in rows)==saved['total_reversals'] and
          sum(r['vehicles'] for r in rows if r['role']=='factorial')==saved['factorial_trips'],
          'manifest counts')
    for f, values in [('rounds', rows), ('factorial', list(cells(rows)))]:
        with (target/(f+'.csv')).open(encoding='ascii',newline='') as file:
            check(list(csv.DictReader(file))==[{k:str(v) for k,v in row.items()} for row in values],
                  'summary mismatch')
    print({k:v for k,v in saved.items() if k!='files'})


if __name__=='__main__':
    main()
