"""Roll up assigned vehicle samples into disjoint 128-tick bins for native playback."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'road')]
from windows import RUNS,EVID,periods,assignments,rows,check,digest,rows_out,to_json

CATEGORIES=('priority','opposite','direction_unassigned')

def aggregate(local,labels,end):
    check(end>0 and end%128==0 and len(local)==len(labels) and np.isin(labels,[0,1,-1]).all(),
          'Bad lane partition')
    t=local['t'].astype(np.int64)
    check(np.all((t>0)&(t<=end)&(t%8==0)),'Outside of recording')
    cells=(t-1)//128
    out=[]
    for key in (1,-1,0):
        valid=labels==key
        for mask in (valid,valid & (local['v100']<10)):
            out.append(np.bincount(cells[mask],minlength=end//128))
    result=np.stack(out,axis=1)
    check(result[:,::2].sum()==len(t) and result[:,1::2].sum()==(local['v100']<10).sum(),
          'Lost corridor counts')
    return result

def prepare(trial,control):
    check(trial.isalnum() and control.isalnum() and trial!=control,'Bad pair')
    source=EVID/'street'
    key=trial+'-'+control
    out=EVID/'view'/key
    maps=json.loads((out/'maps.json').read_text())
    proof=json.loads((source/trial/'verification.json').read_text())
    check([control,trial]==maps['names'] and proof['mechanism_verified'],'Not an eligible trial')
    summary=source/key/'samples.csv'
    references={(r['run'],r['zone']):r for r in rows(summary) if r['phase']=='all'}
    schedule=periods(proof['guard'])
    end=proof['guard']['frames']
    fields=('gaining','gaining_stop','giving','giving_stop','unknown','unknown_stop')
    output=[]
    files={}
    totals=[]
    for arm,name in enumerate(maps['names']):
        manifest=json.loads((source/name/'audit.json').read_text())
        hashes={}
        for leaf in ('cars.bin','street.txt','strip.csv','lanes.csv','segments.csv','census.csv')+(('lanes-borrowed.csv',) if arm else ()):
            hashes[leaf]=digest(RUNS/name/leaf)
            check(hashes[leaf]==manifest['files'][leaf],'Changed input '+name+' '+leaf)
        files[name]=hashes
        _,_,local,_,labels=assignments(RUNS/name,schedule,bool(arm))
        # The initial census at tick zero is a snapshot before observation.
        # The same half-open (0, end] interval is used in the traffic table.
        within=local['t']>0
        series=aggregate(local[within],labels[within],end)
        sums=series.sum(axis=0)
        expected=[int(references[name,zone][field]) for zone in CATEGORIES for field in ('vehicle_samples','near_stop_samples')]
        check(list(sums)==expected and sum(expected[::2])==int(references[name,'corridor']['vehicle_samples']) and
              sum(expected[1::2])==int(references[name,'corridor']['near_stop_samples']),'Directional totals disagree')
        totals.append(expected)
        for i,entry in enumerate(series):
            output.append(dict(arm=arm,hi=(i+1)*128,**dict(zip(fields,map(int,entry)))))
    rows_out(out/'directions.csv',output)
    to_json(out/'directions.json',dict(names=maps['names'],bin_ticks=128,rows=len(output),min_samples=8,
           totals=totals,file=digest(out/'directions.csv'),source=files,samples=digest(summary),
           note='Assignment by phase and slot. Near-stop is engine speed below 0.10. For each direction display at least 8 samples.'))
    print(key,len(output),totals)
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('trial')
    cli.add_argument('control')
    args=cli.parse_args()
    prepare(args.trial,args.control)
