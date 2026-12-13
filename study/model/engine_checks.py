"""Keep nonidentifying counts from Unity and TM:PE logs. No proprietary log dumps."""
import argparse
import csv
import hashlib
from pathlib import Path
import re

from game_audit import ROOT, BATCHES, require, plans


def kind(name):
    if name in plans.REJECTED:
        return 'rejected'
    return {'space0':'calibration','census03':'observation','develop01':'development',
            'lamp':'development','watch':'observation'}.get(name,'evaluation')


def check_frozen(connected=False,signals=False,loads=False,observe=False):
    path=ROOT/'study/results/engine-checks.csv'
    rows=list(plans.read(path))
    expected=['census03']+BATCHES+['space0',*plans.REJECTED]
    if connected:
        import merge
        expected+=list(merge.BATCHES)
    if signals:
        import lights
        expected+=['lamp',*lights.BATCHES]
    if loads:
        import lights
        expected.extend(lights.LOADS)
    if observe:
        expected.append('watch')
    require([r['run'] for r in rows]==expected, 'Runtime coverage changed')
    require(len({r['player_log_sha256'] for r in rows})==len(rows), 'Duplicate runtime record')
    totals={k:0 for k in ('missing_prefab_messages','after_quit_path_errors','after_quit_simulation_errors')}
    for row in rows:
        require(row['game']=='1.21.2-f5-steam-win' and row['tmpe']=='11.9.4.1' and row['tmpe_build']=='11.9.4.25100'
                and row['purpose']==kind(row['run']) and re.fullmatch('[0-9a-f]{64}',row['player_log_sha256']),
                'Unexpected log identity')
        for field in ('study_prefab_warnings','pre_quit_path_errors','pre_quit_simulation_errors'):
            require(int(row[field])==0, 'Active game error or missing required asset')
        for field in totals:
            require(int(row[field])>=0, 'Invalid log count')
            totals[field]+=int(row[field])
    return dict(logs=len(rows),**totals)


def record(name):
    folder = ROOT / "build/study" / name
    path = folder / "player.log"
    player = path.read_text(encoding='utf-8',errors='replace')
    manager = (folder/"TMPE.log").read_text(encoding='utf-8',errors='replace')
    run = (folder/"run.txt").read_text(encoding='utf-8')
    require('COMPLETE' in run and 'FAILED' not in run, "Study did not finish")
    prefix,marker,after = player.partition('Waiting for simulation to quit')
    require(marker and 'Simulation terminated' in after, "Missing shutdown")
    version = re.search('Game Version: ([^\\n ]+)',prefix).group(1)
    mod = re.search(r'TM:PE ([\d.]+) STABLE - Build ([\d.]+)',manager)
    require(version == '1.21.2-f5-steam-win' and mod and
            'TMPE Path-finding patches installed successfully' in manager,"Unexpected runtime")
    missing = re.findall('Unknown prefab: (.*?)  ',prefix)
    assets={"HighwayRamp","Sedan"}
    if name.startswith("merge") or 'two wide exits' in run:
        assets.add("Highway")
    require(assets.isdisjoint(missing), "Unusable fixture")
    row = dict(run=name,purpose=kind(name),game=version,tmpe=mod.group(1),tmpe_build=mod.group(2),
               missing_prefab_messages=len(missing),
               study_prefab_warnings=sum(x in assets for x in missing),
               pre_quit_path_errors=prefix.count("Path find error:"),
               pre_quit_simulation_errors=prefix.count("Simulation error:"),
               after_quit_path_errors=after.count("Path find error:"),
               after_quit_simulation_errors=after.count("Simulation error:"),
               player_log_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    require(not row['pre_quit_path_errors'] and not row['pre_quit_simulation_errors'],
            f"Review active simulation errors in {name}")
    return row


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--inspect", nargs="+")
    p.add_argument("--out",type=Path,default=ROOT / "study/results/engine-checks.csv")
    p.add_argument("--skip-rejected",action='store_true')
    p.add_argument("--connected",action='store_true')
    p.add_argument("--lights",action='store_true')
    p.add_argument("--loads",action='store_true')
    p.add_argument("--watch",action='store_true')
    args=p.parse_args()
    names=['census03']+BATCHES+['space0']
    if not args.skip_rejected:
        names.extend(plans.REJECTED)
    if args.connected:
        import merge
        names.extend(merge.BATCHES)
    if args.lights:
        import lights
        names.extend(['lamp',*lights.BATCHES])
    if args.loads:
        import lights
        names.extend(lights.LOADS)
    if args.watch:
        names.append('watch')
    rows=[record(name) for name in args.inspect or names]
    if args.inspect:
        for r in rows:
            print(r['run'],r['missing_prefab_messages'],r["after_quit_path_errors"],r["after_quit_simulation_errors"])
    else:
        with args.out.open("x",newline="",encoding="utf8") as f:
            out=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
            out.writeheader()
            out.writerows(rows)
        print(len(rows), "logs checked")
