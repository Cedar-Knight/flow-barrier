"""Real probe test of the guarded development path. No Unity mixer in this old build."""
from pathlib import Path
import argparse
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit import check,session_history,isolation,rows,EVID,RUNS,to_json,digest,inspect_log,read_vehicles

def test(name):
    check(name.isalnum(),'Invalid test')
    folder=RUNS.parents[1]/name
    mute=session_history(folder)
    desktop=isolation(folder)
    survey=(folder/'survey.log').read_text(encoding='utf-8')
    pid=next(rows(folder/'isolation.csv'))['pid']
    status=(folder/'quiet.log').read_text(encoding='utf8',errors='replace')
    check('Cities.exe PID '+pid in status and 'Isolation or sound failure=False' in status and
          'Game exited 0' in status,'Background monitor exit')
    check(mute['notification_monitor']['listeners']>0 and mute['process_exit_confirmed_before_restore'],'Session lifetime')
    check((folder/'audio-ok.txt').read_text().strip()==pid,'Session identity')
    check('COMPLETE tick=512 ' in survey and 'Exit dedicated survey' in survey and 'ERROR' not in survey,'Incomplete probe')
    measures=read_vehicles(folder)
    clock=sorted(set(map(int,measures['t'])))
    check(clock==list(range(0,513,8)),'Observer did not advance')
    game=dict(inspect_log(folder))['before_shutdown']
    check(not any(game[k] for k in ('road_path_errors','simulation_errors','exceptions')),'Game errors')
    facts=dict(run=name,profile='Probe',player='Graphics',pid=int(pid),ticks=512,samples=len(clock),
               observations=len(measures),desktop=desktop,mute=mute,save_metadata='unchanged',
               verified_files={k:digest(folder/k) for k in
                  ('isolation.csv','sound.csv','notices.csv','survey.log','player.log','cars.bin','versions.csv','TidalQuiet.exe')})
    where=EVID/'quiet'/'previous'
    where.mkdir(exist_ok=True)
    for k in ('sound.csv','isolation.csv','notices.csv'):(where/k).write_bytes((folder/k).read_bytes())
    to_json(where/'probe.json',facts)
    print(name,len(clock),len(measures),desktop['checks'],mute['checks'],mute['restored'])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('name')
    test(p.parse_args().name)
