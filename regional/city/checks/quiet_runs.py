"""Verify actual process-local mixer and desktop histories, including failed trials."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit import RUNS,EVID,rows,sound,isolation,write_csv,to_json,check

def verify(directory,output):
    report=[]
    for folder in sorted(directory.iterdir()):
        if not folder.is_dir() or not (folder/'sound.csv').exists():continue
        raw=list(rows(folder/'sound.csv'))
        # Do not silently omit partial, failed or live sessions.
        check(raw and raw[-1]['action']=='end',folder.name+' session unfinished')
        try:
            mute,desktop=sound(folder),isolation(folder)
        except (ValueError,FileNotFoundError) as err:
            raise ValueError(f'{folder.name} {err}') from err
        mode,_,player=(folder/'lab.txt').read_text().splitlines()[:3]
        lab=mute['unity'];listener=mute['notification_monitor']
        attach=[r for r in raw if r['action']=='attach']
        report.append(dict(run=folder.name,mode=mode,player=player,pid=raw[0]['pid'],
            elapsed_s=desktop['elapsed_s'],desktop_samples=desktop['checks'],
            foreground_hits=desktop['foreground_samples'],visible_to_user=desktop['interactive_window_samples'],
            sessions=len(attach),original_mutes=' '.join(mute['initial_mutes']),
            first_ms=mute['first_mute_ms'],checks=mute['checks'],reapply=mute['reapplications'],
            gap_ms=mute['longest_check_gap_ms'],restored=mute['restored'],
            after_exit=int(mute['process_exit_confirmed_before_restore']),
            paused_checks=lab['checks'],mixer_checks=lab.get('mixer_checks'),
            notifications=listener.get('wakeups'),save_metadata='unchanged'))
    check(report,'No game session')
    verified=[r for r in report if r['after_exit']]
    check(verified,'No current mixer build')
    sums={k:sum(r[k] for r in report) for k in
        ('desktop_samples','foreground_hits','visible_to_user','sessions','checks','restored','reapply')}
    summary=dict(runs=len(report),**sums,earlier_restore_runs=len(report)-len(verified),
        verified_through_exit=len(verified),longest_gap_ms=max(r['gap_ms'] for r in report),
        max_first_ms=max(r['first_ms'] for r in report),
        scope='Runs with PID session telemetry, regardless of simulation result. Samples cannot measure physical sound.')
    write_csv(output/'runs.csv',list(report[0]),[list(r.values()) for r in report])
    to_json(output/'summary.json',summary)
    return summary

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--runs',type=Path,default=RUNS)
    cli.add_argument('--out',type=Path,default=EVID/'quiet')
    args=cli.parse_args()
    print(verify(args.runs,args.out))
