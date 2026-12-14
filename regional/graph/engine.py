"""Account for engine diagnostics without distributing user paths or engine logs."""
from pathlib import Path
import argparse
import json
import re
from records import check, digest, write_csv
from pack import engine

HERE=Path(__file__).resolve().parents[1]
SUBSETS=('before_shutdown','shutdown','after_quit_request')


def report(path,archived=None):
    counters=engine(path)
    log=(path/'player.log').read_text(encoding='utf8',errors='replace')
    live,marker,end=log.partition('PopsApi: Shutdown complete')
    stopping,marker2,tail=end.partition('Waiting for simulation to quit')
    check(marker and marker2 and 'Simulation terminated' in tail,'Unrecognized shutdown sequence')
    if archived:
        m=json.loads((archived/'manifest.json').read_text(encoding='utf8'))
        check(digest(path/'cars.bin')==m['binary_sha256'],'Mismatched capture')
        check(all(v==m[k] for k,v in counters.items()),'Engine counts differ')
    for phase,text in zip(SUBSETS,(live,stopping,tail)):
        findings=dict(road_path_errors=text.count('Path find error:'),
                      simulation_errors=text.count('Simulation error:'),
                      tmpe_thread=text.count('at TrafficManager.Lifecycle.ThreadingExtension.'),
                      audio_null=text.count('at AudioManager.LateUpdate'),
                      exceptions=len(re.findall(r'\b\w+Exception\b',text)),
                      unknown_prefabs=text.count('Unknown prefab:'),
                      localization=text.count('was not found in the localization files'),
                      component=text.count("Can't add component"))
        if archived and phase==SUBSETS[0]:
            check(sum(findings[k] for k in list(findings)[:5])==0,'Review pre-shutdown exceptions')
        yield phase,findings


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('sessions',nargs='+',help='archive-code=completed-run, use - for excluded')
    ap.add_argument('--out',type=Path,default=HERE/'engine.csv')
    opt=ap.parse_args()
    data=[]
    for spec in opt.sessions:
        code,d=spec.split('=',1)
        path=Path(d)
        sha=digest(path/'player.log')
        archive=HERE/'data'/code if code!='-' else None
        for phase,f in report(path,archive):
            data.append([code,path.name,phase,*f.values(),sha])
    write_csv(opt.out,['map','run','phase',*f.keys(),'engine_log_sha256'],data)
    print('Wrote diagnostics for',len(opt.sessions),'sessions')


if __name__=='__main__':main()
