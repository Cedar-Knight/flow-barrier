"""Same frames and floating-point ONNX weights, new CPU executor."""
import argparse
import time
import numpy as np
from prepare import WORK,select
from detect import Detector,resize
from frames import Feed
from fast import CpuLens
from records import check,digest,write_csv,to_json


def trial(args):
    import onnxruntime as ort
    import openvino as ov
    p=WORK/'models'/args.model/'lens.onnx'
    dst=WORK/'timing'/args.tag
    dst.mkdir(exist_ok=False,parents=True)
    images=[]
    for k,meta in select('dev'):
        f=Feed(WORK/'corpus/camera'/k)
        for index in np.linspace(0,len(f)-1,args.frames,dtype=int):
            images.append((k,int(index),f[index][1].copy()))
    setups=[(t,b) for b in ['ort','ov'] for t in args.threads]
    rng=np.random.default_rng(4462)
    rows=[];table=[];drift=[];matches=[]
    for t in args.threads:
        first=Detector(p,t)
        second=CpuLens(p,t)
        for k,i,image in images:
            x=resize(image)
            a=first.net.run(None,{'rgb':x})[0][0]
            b=second.forward(x)
            diff=np.abs(a-b)
            check(np.isfinite(diff).all(),'Raw predictions')
            drift.append((t,k,i,float(diff.max()),float(diff.mean())))
        del first,second
    print('Raw max drift',max(r[3] for r in drift),flush=True)
    for r in range(2):
        for idx in rng.permutation(len(setups)):
            t,b=setups[idx]
            engine=(Detector if b=='ort' else CpuLens)(p,t)
            for _,_,im in images[:5]:engine(im)
            for k,i,im in images:
                tick=time.perf_counter_ns()
                y=engine(im)
                dt=(time.perf_counter_ns()-tick)*1e-6
                rows.append((t,b,r,k,i,dt,len(y)))
            del engine
    for t,b in setups:
        ms=[x[-2] for x in rows if x[:2]==(t,b)]
        data=dict(threads=t,engine=b,samples=len(ms),p50_ms=float(np.median(ms)),
                  p95_ms=float(np.percentile(ms,95)),mean_ms=float(np.mean(ms)))
        table.append(data)
        print(data,flush=True)
    write_csv(dst/'drift.csv','threads seq frame maximum mean',drift)
    write_csv(dst/'times.csv','threads engine block seq frame ms count',rows)
    to_json(dst/'summary.json',dict(measurements=table,ov=ov.__version__,ort=ort.__version__,model=args.model,
        weights=digest(p),max_drift=max(r[3] for r in drift),files={f.name:digest(f) for f in dst.glob('*.csv')}))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('model')
    cli.add_argument('tag')
    cli.add_argument('--threads',nargs='+',type=int,default=[2,4])
    cli.add_argument('--frames',type=int,default=16)
    trial(cli.parse_args())
