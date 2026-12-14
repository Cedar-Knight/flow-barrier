"""Export the selected network, check its numerical parity on development views."""
import argparse
from pathlib import Path
import time
import numpy as np
import cv2
import torch
import onnx
from train import load_model
from prepare import WORK,select,WIDTH,HEIGHT
from records import check,digest,to_json
from detect import Detector,resize,decode
from frames import Feed


def export(model,threads):
    folder=WORK/'models'/model
    m=load_model(folder/'best.pt')
    m.eval()
    torch.set_num_threads(3);cv2.setNumThreads(1)
    graph=folder/'lens.onnx'
    if graph.exists():raise FileExistsError(graph)
    with torch.inference_mode():
        torch.onnx.export(m,(torch.zeros(1,3,HEIGHT,WIDTH),),str(graph),opset_version=17,
                          input_names=['rgb'],output_names=['peaks'],dynamo=False)
    onnx.checker.check_model(str(graph))
    baseline=Detector(graph,threads=1)
    imgs=[];test=[];diff=[]
    with torch.inference_mode():
        for name,_ in select('dev'):
            view=Feed(WORK/'corpus'/'camera'/name)
            for i in np.linspace(0,len(view)-1,12,dtype=int):
                rgb=view[i][1].copy()
                x=resize(rgb)
                ref=m(torch.from_numpy(x)).numpy()
                got=baseline.net.run(None,{'rgb':x})[0]
                err=np.abs(got-ref)
                check(np.isfinite(err).all() and float(err.max())<.002,'ONNX divergence')
                a=decode(got[0]);b=decode(ref[0])
                test.append(dict(key=name,frame=int(i),max=float(err.max()),mean=float(err.mean()),
                                 onnx=len(a),torch=len(b)))
                diff.append(np.size(a)!=np.size(b))
                imgs.append(rgb)
    timings=[]
    for n in threads:
        worker=Detector(graph,n)
        for im in imgs[:6]:worker(im)
        elapsed=[]
        for r in range(2):
            for im in imgs:
                begin=time.perf_counter_ns();worker(im)
                elapsed.append((time.perf_counter_ns()-begin)/1e6)
        timings.append(dict(threads=n,n=len(elapsed),p50_ms=float(np.median(elapsed)),p95_ms=float(np.percentile(elapsed,95))))
        print(timings[-1],flush=True)
    note=dict(sha=digest(graph),checkpoint=digest(folder/'best.pt'),samples=test,timing=timings,
              max_error=max(r['max'] for r in test),different_count=int(sum(diff)))
    to_json(folder/'export.json',note)
    print(note['sha'],note['max_error'],note['different_count'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('model')
    p.add_argument('--threads',nargs='+',type=int,default=[1,2,4])
    opts=p.parse_args()
    export(opts.model,opts.threads)
