"""Private pipe worker for the dedicated game launcher.

Input is RGB24, camera index, frame clock and mount pose. No game API, path to
the scenario or path to a score directory is supplied to this process.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from collections import deque
import argparse
import struct
import time
import numpy as np
from detect import Detector
from frames import Packet,PACKET
from optics import W,H,BYTES
from tracking import Monitor,Settings

REQUEST=struct.Struct('<4sI')
REPLY=struct.Struct('<4sI18fI')
DRAW=struct.Struct('<5f')
PERIOD=128.
OVERLAYS=20
# Dedicated road only. Physical lane centres are at ±2.5 and ±7.5 m.
# Guard rails and the painted shoulder do not belong to the travel lanes.
# This is static surveyed geometry in the road frame, independent of traffic.
TRIAL_LIMIT=8.75


class Station:
    """One short, causal rolling interval per camera. IDs never leave a station."""
    def __init__(self,settings):
        self.track=Monitor(settings)
        self.entries=deque()
        self.obs=deque()

    def read(self,packet,dets,usable):
        t=packet.time
        row=self.track.sample(packet,dets)
        while self.entries and self.entries[0][0]<=t-PERIOD:self.entries.popleft()
        while len(self.obs)>=2 and self.obs[1][0]<=t-PERIOD:self.obs.popleft()
        for p in row.pairs:self.entries.append((t,0 if p.sign>0 else 1,0))
        for tr in row.lines:self.entries.append((t,0 if tr.sign>0 else 1,1 if tr.entry else 2))
        summary=np.zeros((2,7),float)
        for item in row.objects:
            side=0 if item.sign>0 else 1
            b=summary[side]
            b[3]+=1
            b[4]+=int(item.stopped)
            b[5]+=min(1.,item.speed/.55)
            b[6]+=item.quality
        self.obs.append((t,summary,usable))
        out=np.zeros((2,7),float)
        span=0.;gap=0.;valid=0.
        a=self.obs[0]
        for b in list(self.obs)[1:]:
            dt=b[0]-max(t-PERIOD,a[0]);span+=dt
            gap=max(gap,b[0]-a[0])
            if a[2] and b[0]-a[0]<=self.track.cfg.max_gap:
                out[:,3:]+=dt*a[1][:,3:]
                valid+=dt
            a=b
        for _,direct,event in self.entries:out[direct,event]+=1
        for part in out:
            n=part[3]
            if n>0:part[4:]/=n
            else:part[5]=1.
            part[3]=n/max(1.,valid)
        return (span,valid,gap,*out.ravel())


def exact(stream,n):
    data=stream.read(n)
    if len(data)==n:return data
    result=bytearray(data)
    while len(result)<n:
        more=stream.read(n-len(result))
        if not more:raise EOFError('Partial sensor message')
        result.extend(more)
    return result


def serve(net,stream,sink,settings):
    state={}
    sink.write(b'TDL3');sink.flush()
    while True:
        first=stream.read(4)
        if not first:return
        if len(first)<4:first+=exact(stream,4-len(first))
        # A .NET Framework redirected StreamWriter can emit its UTF-8 preamble
        # once before callers access BaseStream. Mono may emit no preamble.
        if not state and first[:3]==b'\xef\xbb\xbf':first=first[3:]+exact(stream,3)
        if first==b'QUIT':return
        if first!=b'CAM3':raise ValueError('Optical stream header '+first.hex())
        site=struct.unpack('<I',exact(stream,4))[0]
        if site>=5:raise ValueError('Camera address')
        packet=Packet.from_bytes(exact(stream,PACKET.size))
        raw=exact(stream,BYTES)
        rgb=np.frombuffer(raw,np.uint8).reshape((H,W,3))[::-1]
        if packet.frame==0:state[site]=Station(settings)
        if site not in state:raise ValueError('Unknown camera')
        begin=time.perf_counter_ns()
        sample=rgb[::12,::12]
        usable=bool(np.std(sample)>=5.0 and 3.0<sample.mean()<252.)
        det=net(rgb) if usable else np.zeros((0,10),np.float32)
        stats=state[site].read(packet,det,usable)
        candidates=det[det[:,4]>=settings.high]
        if len(candidates):
            x,z=packet.camera.intersect(candidates[:,5:7]).T
            candidates=candidates[(np.abs(x)<=settings.outer)&(z>=8.)&(z<=52.)]
        overlays=candidates[:OVERLAYS,:5]
        delay=(time.perf_counter_ns()-begin)*1.e-6
        sink.write(REPLY.pack(b'OBS3',packet.frame,*stats,delay if usable else -1.,len(overlays)))
        sink.write(np.ascontiguousarray(overlays,dtype='<f').tobytes())
        sink.flush()


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--model',type=Path,required=True)
    cli.add_argument('--threads',type=int,default=2)
    cli.add_argument('--high',type=float,default=.28)
    cli.add_argument('--low',type=float,default=.09)
    cli.add_argument('--device',choices=('cpu','npu','igpu','auto'),default='cpu')
    opts=cli.parse_args()
    if not 1<=opts.threads<=8:raise ValueError('CPU threads')
    device=opts.device
    frame=np.full((H,W,3),127,np.uint8)
    if device!='cpu':
        try:
            from fast import Accelerator
            chosen='npu' if device=='auto' else device
            detector=Accelerator(opts.model,chosen)
            for _ in range(3):detector(frame)
            print('device',chosen,detector.device,file=sys.stderr,flush=True)
        except Exception:
            if device!='auto':raise
            print('NPU unavailable. Starting CPU.',file=sys.stderr,flush=True)
            device='cpu'
    if device=='cpu':
        detector=Detector(opts.model,opts.threads)
        for _ in range(3):detector(frame)
        print('device cpu',file=sys.stderr,flush=True)
    serve(detector,sys.stdin.buffer,sys.stdout.buffer,Settings(opts.high,opts.low,outer=TRIAL_LIMIT))
