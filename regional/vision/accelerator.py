"""Development-only latency and consistency probe on this machine."""
import argparse
import time
import traceback
import numpy as np
from prepare import WORK,select
from detect import Detector,decode,resize
from frames import Feed
from fast import Accelerator
from records import check,digest,write_csv,to_json


def run(args):
    import openvino as ov
    path=WORK/'models'/args.model/'lens.onnx'
    folder=WORK/'timing'/args.tag
    folder.mkdir(exist_ok=False,parents=True)
    images=[]
    model=Detector(path,4)
    for k,_ in select('dev'):
        f=Feed(WORK/'corpus/camera'/k)
        for index in np.linspace(0,len(f)-1,args.n,dtype=int):
            im=f[index][1].copy()
            raw=model.net.run(None,{'rgb':resize(im)})[0][0]
            images.append((k,int(index),im,raw))
    data={};results=[];errors={}
    for mode in args.modes:
        try:
            before=time.perf_counter()
            accel=Accelerator(path,mode)
            sec=time.perf_counter()-before
            print(mode,accel.device,'compiled',round(sec,2),flush=True)
            for j in range(8):accel(images[j][2])
            ms=[];diff=[];ref=[];mis=0;repeat=0
            for rep in range(2):
                for j,(name,i,image,target) in enumerate(images):
                    tick=time.perf_counter_ns()
                    out=accel.forward(resize(image))
                    boxes=decode(out)
                    dt=(time.perf_counter_ns()-tick)*1.e-6
                    check(np.isfinite(out).all(),'nonfinite activations')
                    error=float(np.abs(target-out).max())
                    ms.append(dt);diff.append(error)
                    n=len(decode(target))
                    mis+=int(n!=len(boxes))
                    if not rep:ref.append(boxes.copy())
                    else:repeat+=int(not np.array_equal(boxes,ref[j]))
                    results.append((mode,name,i,rep,dt,error,n,len(boxes)))
            record=dict(device=accel.device,compile=sec,median_ms=float(np.median(ms)),p95=float(np.percentile(ms,95)),
                        n=len(ms),mismatch=mis,max_error=max(diff),nonrepeat=repeat)
            print(mode,record,flush=True)
            data[mode]=record
            del accel
        except Exception:
            errors[mode]=traceback.format_exc()
            print(mode,errors[mode][-400:],flush=True)
    write_csv(folder/'performance.csv','mode key i trial ms maximum count_ref count',results)
    to_json(folder/'summary.json',dict(speeds=data,errors=errors,version=ov.__version__,algorithm=args.model,
            sha=digest(path),numbers=digest(folder/'performance.csv')))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('model')
    cli.add_argument('tag')
    cli.add_argument('--modes',nargs='+',default=['igpu','half','npu'])
    cli.add_argument('--n',type=int,default=12)
    run(cli.parse_args())
