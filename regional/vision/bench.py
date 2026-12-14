"""Interleave variants on identical frames. File I/O excluded, preprocessing included."""
import argparse
import json
import time
import numpy as np
from prepare import WORK,select
from frames import Feed
from detect import Detector
from nano import Nano
from tracking import Monitor,Settings
from records import check,digest,to_json,write_csv


def bench(tags,threads,n,output):
    root=WORK/'timing'/output
    root.mkdir(parents=True,exist_ok=False)
    images=[]
    for k,_ in select('dev'):
        f=Feed(WORK/'corpus/camera'/k)
        for i in np.linspace(0,len(f)-1,n,dtype=int):
            images.append((k,int(i),f[i][1].copy()))
    order=np.random.default_rng(1602)
    numbers=[];specs={}
    for tag in tags:
        model=WORK/'yolox_nano.onnx' if tag=='nano' else WORK/'models'/tag/'lens.onnx'
        specs[tag]=dict(sha=digest(model),bytes=model.stat().st_size)
    jobs=[(tag,t) for tag in tags for t in threads]
    # Rotate blocks to avoid one model always receiving the hottest CPU.
    for trial in range(2):
        for idx in order.permutation(len(jobs)):
            tag,t=jobs[idx]
            detector=Nano(WORK/'yolox_nano.onnx',t) if tag=='nano' else Detector(WORK/'models'/tag/'lens.onnx',t)
            for _,_,im in images[:4]:detector(im)
            elapsed=[]
            for name,i,image in images:
                start=time.perf_counter_ns()
                count=len(detector(image))
                ms=(time.perf_counter_ns()-start)/1e6
                elapsed.append(ms);numbers.append((tag,t,trial,name,i,count,ms))
            print(tag,t,trial,round(float(np.median(elapsed)),3),round(float(np.percentile(elapsed,95)),3),flush=True)
            del detector
    summary=[]
    for tag,t in jobs:
        values=[v[-1] for v in numbers if v[:2]==(tag,t)]
        summary.append(dict(tag=tag,threads=t,n=len(values),p50=float(np.median(values)),p95=float(np.percentile(values,95)),
                            mean=float(np.mean(values))))
    write_csv(root/'timings.csv','model threads trial sequence frame detections ms',numbers)
    to_json(root/'summary.json',dict(variants=specs,summary=summary,rows=digest(root/'timings.csv')))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('out')
    cli.add_argument('tags',nargs='+')
    cli.add_argument('--threads',type=int,nargs='+',default=[1,2,4])
    cli.add_argument('--frames',type=int,default=16)
    args=cli.parse_args()
    bench(args.tags,args.threads,args.frames,args.out)
