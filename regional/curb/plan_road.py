"""Static widths from a road survey. Never pass dynamic game data to the observer."""
from pathlib import Path
import sys
import argparse
import json

HERE=Path(__file__).resolve().parent
REG=HERE.parent
ROOT=REG.parent
sys.path.insert(0,str(REG/'confirm'))
import trial
from trial import records,ensure,put,digest,read,encode
BASE=ROOT/'build/regional'
AREA=BASE/'curb'
PROBE=BASE/'alpine01'
STAGE=AREA/'probe'
LAST=BASE/'tornado01'
PLAN=HERE/'layout.json'
CANDIDATES=HERE/'positions.csv'
CITY='Alpine Villages'
OUT=HERE/'evidence'
PINS=('protocol.md','Observe.ps1','plan_road.py','pixel.py','evaluate.py','collect.py',
      '../confirm/trial.py','../confirm/census.py','../vision/worker.py','../vision/tracking.py')


def widths(folder,sites):
    lanes=records(folder/'lanes.csv')
    result={}
    for pair in sites:
        active=[z for z in lanes if int(z['segment'])==pair['segment'] and int(z['passenger'])]
        ensure(len(active) in (2,4,6),'wrong lane count')
        values=[(abs(float(z['lateral'])),float(z['width'])/2) for z in active]
        size=max(a+b for a,b in values)
        ensure(1<=size<=22,'width')
        for side in ('high','low'):
            result[pair[side]]=size
    return result


def setup():
    trial.CITY=CITY
    trial.RANK=CANDIDATES


def design():
    setup()
    hashes={k:digest(PROBE/k) for k in read(REG/'confirm/layout.json')['survey']}
    cfg=trial.design(hashes)
    for p in cfg['pairs']:
        for k in ('high','low','id'):p[k]=p[k].replace('new','hill')
    cfg['batch']=[z.replace('new','hill') for z in cfg['batch']]
    prior=read(REG/'confirm/layout.json')
    cfg['bands']={'confirm':widths(LAST,prior['pairs']),'curb':widths(PROBE,cfg['pairs'])}
    cfg['code']={f:digest(HERE/f) for f in PINS}
    return cfg


def frozen():
    ensure(design()==read(PLAN),'survey, model or analysis files changed')
    return read(PLAN)


def main():
    q=argparse.ArgumentParser(description=__doc__)
    q.add_argument('--select',action='store_true')
    q.add_argument('--check',action='store_true')
    p=q.parse_args()
    trial.validate()
    if p.select:
        ensure((PROBE/'survey.txt').read_text(encoding='ascii').splitlines()==[CITY,'4096'],'wrong scene')
        log=(PROBE/'survey.log').read_text(encoding='utf8')
        ensure('COMPLETE tick=4096 ' in log and 'Exit dedicated survey' in log and 'ERROR' not in log,'survey failed')
        ensure(not list((AREA/'captures').glob('*/capture.log')),'prior capture')
        put(CANDIDATES,trial.render_positions(PROBE))
        put(PLAN,encode(design()))
        import census
        from diagnostics import inspect_log
        from records import read_vehicles,validate
        census.RANK=CANDIDATES
        census.locked=frozen
        diag=dict(inspect_log(PROBE))
        ensure(not any(list(diag['before_shutdown'].values())[:5]),'check live survey log')
        proof=dict(survey=census.reproduce(PROBE),lifecycle=validate(PROBE,read_vehicles(PROBE)),
                   log=diag,log_sha256=digest(PROBE/'player.log'))
        put(OUT/'selection.json',encode(proof))
        print(proof['lifecycle'])
    cfg=frozen()
    if not p.check:
        for rel,body in trial.overlay().items():
            put(STAGE/rel,body)
            ensure(digest(STAGE/rel)==cfg['artifact'][rel],'paired harness')
        put(STAGE/'plan.txt','\n'.join(cfg['batch']))
    print(digest(PLAN),len(records(CANDIDATES)),cfg['bands'],*cfg['batch'],sep='\n')


if __name__=='__main__':
    main()
