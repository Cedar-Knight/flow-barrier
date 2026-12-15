"""Re-evaluate the same image proposals. Never consume game state to form an estimate."""
import argparse
import csv
import hashlib
from pathlib import Path
import sys
import struct
import numpy as np
from metrics import check,rows,to_json,save,RUNS,EVID,digest
from median import median_sign
import score

HEADER=struct.Struct('<iiidi')
COLUMNS=('span','valid','gap',*tuple(f'{key}_{side}' for side in ('f','b') for key in
         ('pairs','in','out','stock','stopped','speed','quality')))
def compare(folder,stage):
    # Import only the image workers. Verify the frozen proposal and tracking code.
    import json
    manifest=json.loads((folder/'worker.json').read_text())
    for name,expected in manifest.items():
        if name!='worker.py':check(digest(stage/name)==expected,'Staged sensor changed '+name)
    sys.path.insert(0,str(stage))
    from tracking import Track,Settings,Monitor
    from occupied import QueueMonitor
    if not hasattr(Track,'original_city_sign'):Track.original_city_sign=Track.sign
    import worker
    from frames import Packet
    from optics import Camera
    # Only the direction prior is different. Both see the exact same proposals,
    # frame numbers, timestamps, calibration and image-quality mask.
    settings=list(map(float,(folder/'lens.txt').read_text().splitlines()))
    profile=Settings(settings[1],settings[2],outer=9.0)
    live=(folder/'tracker.txt').read_text().strip()
    methods={'Original':Track.original_city_sign,'Median':property(median_sign),
             'Persistent':property(median_sign),'LowerThreshold':property(median_sign)}
    estimates={k:[] for k in methods}
    memory={name:{} for name in methods}
    maximum=0
    with (folder/'features.bin').open('rb') as reader:
        for r in rows(folder/'optical.csv'):
            b,site,index,t,n=HEADER.unpack(reader.read(HEADER.size))
            check((b,site,index)==tuple(int(r[k]) for k in ('round','site','frame')),'Proposal key')
            check(abs(float(r['t'])-t)<1.e-7 and 0<=n<=4096,'Proposal time')
            raw=np.frombuffer(reader.read(n*40),'<f4').reshape(n,10)
            packet=Packet(index,t,Camera(9.,24.,45.,float(r['offset']))).validate()
            for name,method in methods.items():
                Track.sign=method
                bank=memory[name]
                if index==0:
                    station=bank[b,site]=worker.Station(profile)
                    if name=='Persistent':station.track=QueueMonitor(profile)
                    elif name=='LowerThreshold':station.track=Monitor(Settings(.28,settings[2],outer=9.0))
                    else:station.track=Monitor(profile)
                state=bank[b,site].read(packet,raw,float(r['model_ms'])>=0)
                if live==name:
                    gap=max(abs(float(r[key])-f) for key,f in zip(COLUMNS,state,strict=True))
                    maximum=max(maximum,gap)
                value=dict(r)
                for k,f in zip(COLUMNS,state,strict=True):value[k]=f
                estimates[name].append(value)
        check(not reader.read(1),'Unlinked proposal packet')
    Track.sign=Track.original_city_sign
    check(maximum<.01,'Tracker replay diverged '+str(maximum))
    return estimates,round(float(maximum),7)

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('names',nargs='+')
    cli.add_argument('--out',type=Path,default=EVID/'eyes')
    cli.add_argument('--sensor',type=Path,default=RUNS.parent/'optics/camera')
    args=cli.parse_args()
    for name in args.names:
        folder=RUNS/name
        # Ground truth is first accessed after both sets of estimates are final.
        bank,residual=compare(folder,args.sensor)
        out=args.out/name
        print(name,'replay residual',residual)
        report=[]
        for method,estimates in bank.items():
            data=score.evaluate(folder,estimates)
            save(out,method.lower()+'.csv',data)
            for rec in score.summary(data):
                report.append(dict(tracker=method,**rec))
                print(method,rec['budget'],rec['agreement'],rec['active'],rec['correct_active'],rec['false_actions'],rec['reverse_calls'])
        save(out,'ablation.csv',report)
        to_json(out/'replay.json',dict(input_hash=digest(folder/'features.bin'),estimates_per_method=len(bank['Original']),
                max_error=residual,live=(folder/'tracker.txt').read_text().strip()))
if __name__=='__main__':main()
