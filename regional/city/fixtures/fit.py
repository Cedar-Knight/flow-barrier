"""Fit a site-specific home position without moving street furniture.

This is a development replay. It cannot predict the next driver's trajectory.
"""
from pathlib import Path
import sys
import json
import numpy as np
import measure
from audit import EVID,RUNS,rows,digest,check,write_csv,to_json
from modules import lateral_profile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
from articulated import abscissas,arc_margin,offset
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'checks'))
from band import measure as gauge

ROOT=EVID/'fixtures'
PAD=.30

def fit():
    pins=measure.road(3,136)
    centre=pins[0,68].copy()
    z=offset()+(1-offset()/6)*lateral_profile(136)
    x=abscissas(z)
    turn=np.max(np.abs(np.diff(np.rad2deg(np.arctan2(np.diff(z,axis=1),np.diff(x,axis=1))),axis=1)))
    maximum=np.hypot(np.diff(x,axis=0),np.diff(z,axis=0)).max()
    check(turn<10 and maximum<.09 and np.all(np.diff(z,axis=0)>=-1e-7),'Kinematics')
    pins[:,:,0]=centre[0]+x
    pins[:,:,2]=centre[2]+z
    lights=sorted((r for r in rows(ROOT/'fixture01/projections.csv') if
                   r['name']=='Avenue Light' and r['site']=='3'),key=lambda r:float(r['x']))
    tests=[]
    check(len(lights)==8 and all(int(r['views'])==2 for r in lights),'Missing lamp')
    for r in lights:
        trial=measure.distance(pins,[float(r[k]) for k in 'xyz'])
        tests.append([r['segment'],r['x'],r['z'],trial['nearest_pose'],trial['nearest_link'],
                      round(trial['gap_m']-PAD,6)])
    check(min(r[-1] for r in tests)>.05,'Insufficient margin')
    write_csv(ROOT/'predictions.csv','segment x z pose link gap_m',tests)
    print('lamp min',min(r[-1] for r in tests),'max angle',turn,'travel',maximum,flush=True)
    result=[]
    for name in ('line04','line05','railF1','railF2'):
        proof=json.loads((EVID/'street'/name/'rail.json').read_text())
        source=RUNS/name/'envelope.csv'
        check(digest(source)==proof['files']['envelope.csv'],'Changed source')
        rows_in=np.loadtxt(source,skiprows=1,delimiter=',')
        tick,key,_,a,b,da,db,_=rows_in[rows_in[:,2]==0].T
        b+=6-proof['geometry']['shift_m']
        gap=arc_margin(a,b,da,db,x[0],z[0])
        k=gap.argmin()
        result.append([name,len(a),int(tick[k]),int(key[k]),a[k],b[k],da[k],db[k],
                       round(gap[k],7),int(np.count_nonzero(gap<=0))])
        print(name,len(a),result[-1][-2:],flush=True)
    write_csv(ROOT/'fitting.csv','run boxes tick vehicle x z dx dz gap_m contacts',result)

def publish(ref):
    survey=ROOT/'metrology'/ref
    verified=gauge(survey)
    summary=json.loads((survey/'summary.json').read_text())
    check(verified==summary['result'] and verified['radius_m']<=PAD,'No calibration')
    check(all(int(r['contacts'])==0 for r in rows(ROOT/'fitting.csv')),'Historical failure')
    position=sorted((r for r in rows(ROOT/'fixture01/projections.csv') if
                   r['name']=='Avenue Light' and r['site']=='3'),key=lambda r:float(r['x']))
    write_csv(ROOT/'lamp-gate.csv','segment x y z radius_m',
              [[r['segment'],r['x'],r['y'],r['z'],PAD] for r in position])
    files=('fitting.csv','predictions.csv','lamp-gate.csv')
    to_json(ROOT/'gate.json',dict(source=ref,radius_m=PAD,minimum_m=.05,
             files={p:digest(ROOT/p) for p in files}))

if __name__=='__main__':
    if len(sys.argv)==1:fit()
    else:publish(sys.argv[1])
