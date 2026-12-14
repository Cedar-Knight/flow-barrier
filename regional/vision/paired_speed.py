"""Serial, rotated throughput check on development-only images after training.

Not used to pick the deployment or for passage scoring. Keep the game closed.
Reads the RGB archive, then times one warm request from resize to the
rolling aggregate. Wall clock includes accelerator wait but excludes file I/O,
the camera render, subprocess pipes and UI. CPU time is for this process only.
"""
from __future__ import annotations
from collections import Counter
from pathlib import Path
import argparse
import time
import sys
import numpy as np
from describe import WORK,HERE,verify_locked,digest,rows,check,read
from records import write_csv,to_json
from frames import Feed
from worker import Station,Settings
from nano import Nano
from detect import Detector
from fast import Accelerator


def main(dest):
    import onnxruntime as ort,openvino as ov
    dest.mkdir(exist_ok=False,parents=True)
    cfg=verify_locked()
    name=cfg['choice']
    spec=cfg['candidates']
    own=WORK/'models'/name/'lens.onnx'
    baseline=WORK/'yolox_nano.onnx'
    model={};warm={};meta={}
    for k in ['nano','cpu','npu']:
        t=time.perf_counter()
        onnx=baseline if k=='nano' else own
        source='nano' if k=='nano' else name
        if k=='npu':d=Accelerator(onnx,'npu')
        else:d=(Nano if k=='nano' else Detector)(onnx,4)
        sec=time.perf_counter()-t
        model[k]=d
        warm[k]=Settings(**spec[source]['settings'])
        check(digest(onnx)==spec[source]['weights'],'model hash')
        meta[k]=dict(weights=digest(onnx),device=getattr(d,'device','CPU'),setup_s=sec)
    generator=np.random.default_rng(14362)
    order=['nano','cpu','npu']
    # Fifteen non-overlapping windows. Each method is first, second and third
    # once within each clip. The same contiguous exposures are used in all arms.
    results=[]
    for j in range(1,6):
        key='garden%02d'%j
        feed=Feed(WORK/'corpus/camera'/key)
        order=list(generator.permutation(order))
        for step,a in enumerate((80,424,720)):
            samples=[feed[i] for i in range(a-8,a+48)]
            for rank,k in enumerate(order[step:]+order[:step]):
                station=Station(warm[k])
                for i,(stamp,rgb) in enumerate(samples):
                    tick=time.perf_counter_ns();ct=time.process_time_ns()
                    detections=model[k](rgb)
                    mid=time.perf_counter_ns()
                    output=station.read(stamp,detections,True)
                    end=time.perf_counter_ns();ce=time.process_time_ns()
                    if i<8:continue
                    results.append([str(k),key,step,rank,stamp.frame,len(detections),(mid-tick)*1e-6,
                            (end-mid)*1e-6,(end-tick)*1e-6,(ce-ct)*1e-6,output[3],output[10]])
        print('Processed',key,flush=True)
    seen=Counter((x[0],x[3]) for x in results)
    check(len(seen)==9 and set(seen.values())=={240},'order imbalance')
    exposures={k:sorted((v[1],v[4]) for v in results if v[0]==k) for k in model}
    check(len(set(exposures['cpu']))==720 and exposures['cpu']==exposures['npu']==exposures['nano'],'unpaired timing')
    for k in model:
        x=np.asarray([v[6:10] for v in results if v[0]==k])
        q=meta[k];q['frames']=len(x)
        for i,key in enumerate(('detect','aggregate','total','process_cpu')):
            q[key]=dict(p50=float(np.median(x[:,i])),p95=float(np.percentile(x[:,i],95)),mean=float(np.mean(x[:,i])))
        print(k,q['total'],q['process_cpu'])
    csv=dest/'paired-speed.csv'
    write_csv(csv,'method clip block order frame boxes detect_ms track_ms wall_ms process_ms f b',results)
    out=dict(variants=meta,ort=ort.__version__,openvino=ov.__version__,python=sys.version.split()[0],
             metrics=digest(csv),script=digest(Path(__file__)),lock=digest(HERE/'locked.json'))
    to_json(dest/'speed.json',out)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('out',type=Path)
    main(p.parse_args().out)
