"""Standalone pixel replay. Accepts only the optical feed, model and output paths."""
from pathlib import Path
import argparse
import hashlib
import json
import time
import numpy as np
from detect import FIELD,Detector,MAX
from frames import Feed


def fingerprint(path):
    sha=hashlib.sha256()
    with Path(path).open('rb') as src:
        for buf in iter(lambda:src.read(1048576),b''):sha.update(buf)
    return sha.hexdigest()


def run(camera,detector,path):
    if {p.name for p in camera.iterdir()}!={'rgb.raw','mount.csv'}:
        raise ValueError('Separate public sensor folder required')
    feed=Feed(camera)
    images=hashlib.sha256()
    ticks=[];boxes=[];timings=[]
    offsets=[0]
    for i in range(len(feed)):
        packet,rgb=feed[i]
        images.update(feed.raw[i])
        ticks.append(packet.time)
        begin=time.perf_counter_ns()
        result=detector(rgb)
        timings.append((time.perf_counter_ns()-begin)*1e-6)
        if result.shape[1:]!=(len(FIELD),) or len(result)>MAX or not np.isfinite(result).all():
            raise ValueError('Prediction schema')
        boxes.append(result)
        offsets.append(offsets[-1]+len(result))
    np.savez_compressed(path,times=np.asarray(ticks),offsets=np.asarray(offsets),
                        boxes=np.vstack(boxes),elapsed=np.asarray(timings))
    return dict(key=camera.name,frames=len(feed),detections=sum(map(len,boxes)),sha_rgb=images.hexdigest(),
                sha_mount=fingerprint(camera/'mount.csv'),output=fingerprint(path),
                median_ms=float(np.median(timings)),p95_ms=float(np.percentile(timings,95)))


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--model',required=True,type=Path)
    cli.add_argument('--kind',choices=['lens','nano'],default='lens')
    cli.add_argument('--out',type=Path,required=True)
    cli.add_argument('--threads',type=int,default=2)
    cli.add_argument('--device',choices=('cpu','igpu','npu'),default='cpu')
    cli.add_argument('feeds',type=Path,nargs='+')
    args=cli.parse_args()
    dest=args.out
    dest.mkdir(parents=True,exist_ok=False)
    if args.kind=='nano':
        if args.device!='cpu':raise ValueError('Generic reference requires CPU')
        from nano import Nano
        engine=Nano(args.model,args.threads)
    elif args.device!='cpu':
        from fast import Accelerator
        engine=Accelerator(args.model,args.device)
    else:engine=Detector(args.model,args.threads)
    warm=Feed(args.feeds[0])
    for i in range(min(12,len(warm))):engine(warm[i][1])
    sources=('detect.py','optics.py','frames.py','replay.py')+(('nano.py',) if args.kind=='nano' else ())
    if args.device!='cpu':sources+=('fast.py',)
    src=Path(__file__).parent
    note=dict(model=fingerprint(args.model),kind=args.kind,device=args.device,threads=args.threads,field=FIELD,
              code={k:fingerprint(src/k) for k in sources},captures=[])
    for feed in args.feeds:
        output=dest/(feed.name+'.npz')
        if output.exists():raise FileExistsError(output)
        r=run(feed,engine,output)
        print('{key} {frames} {detections} median={median_ms:.2f} ms p95={p95_ms:.2f} ms'.format(**r),flush=True)
        note['captures'].append(r)
    (dest/'run.json').write_text(json.dumps(note,indent=2)+'\n',encoding='ascii',newline='\n')


if __name__=='__main__':main()
