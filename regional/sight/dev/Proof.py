"""Re-submit only RGB+pose+clock. Compare every non-timing response bit with the live game.

No test or reference table is read here. The worker only sees the original
CAM3 request stream. This is also a cold launch test of the packaged runtime.
"""
from pathlib import Path
from contextlib import ExitStack
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from verify import SENSOR,WORK,rows,sha,check

INPUT=struct.Struct('<4sI4sIdffff')
OUTPUT=struct.Struct('<4sI18fI')
BYTES=640*360*3


def exact(f,n):
    data=f.read(n)
    if len(data)!=n:raise EOFError('Camera reply')
    return data


def packed(v):
    return struct.pack('<f',float(v))


def submit(session,python,base):
    threads,a,b=(session/'lens.txt').read_text(encoding='ascii').splitlines()
    argv=[str(python),'-I','-B','-u',str(base/'worker.py'),'--model',str(base/'lens.onnx'),
          '--threads',threads,'--high',a,'--low',b]
    hardware=session/'device.txt'
    if hardware.exists():argv+=['--device',hardware.read_text(encoding='ascii').strip()]
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('TIDAL_')}
    env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    with ExitStack() as ctx:
        p=ctx.enter_context(subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
              cwd=base,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)))
        frames={};counts={};files={}
        tape=hashlib.sha256();stats=hashlib.sha256()
        count=boxes=0
        try:
            check(exact(p.stdout,4)==b'TDL3','Worker handshake')
            for r in rows(session/'optical.csv'):
                i=int(r['frame']);j=int(r['site'])
                key=f"camera-{r['round']}-{j}.raw"
                if key not in frames:
                    frames[key]=ctx.enter_context((session/key).open('rb'))
                    counts[key]=0
                    files[key]=hashlib.sha256()
                check(i==counts[key],'Frame index')
                raw=exact(frames[key],BYTES)
                files[key].update(raw)
                packet=INPUT.pack(b'CAM3',j,b'CAM1',i,float(r['t']),9.,24.,45.,float(r['offset']))
                p.stdin.write(packet);p.stdin.write(raw);p.stdin.flush()
                tape.update(packet);tape.update(raw)
                reply=OUTPUT.unpack(exact(p.stdout,OUTPUT.size))
                check(reply[0]==b'OBS3' and reply[1]==i and reply[-1]==int(r['boxes']),'sequence or overlay count')
                n=reply[-1]
                exact(p.stdout,n*20)
                check((reply[-2]<0)==(float(r['model_ms'])<0),'image validity flag')
                for k,v in zip(SENSOR[:-1],reply[2:-2],strict=True):
                    if packed(v)!=packed(r[k]):
                        raise ValueError(f"{key} frame {i} {k} {v} vs {r[k]}")
                    stats.update(packed(v))
                counts[key]+=1;count+=1;boxes+=n
                if not count%500:print('Verified',count,flush=True)
            check(all(not f.read(1) for f in frames.values()),'Extra bytes')
            p.stdin.write(b'QUIT');p.stdin.flush()
            check(p.wait(timeout=20)==0,'Exit status')
        finally:
            if p.poll() is None:p.kill()
    return dict(frames=count,overlays=boxes,values=count*17,sha_input=tape.hexdigest(),sha_values=stats.hexdigest(),
                model=sha(base/'lens.onnx'),rgb={k:v.hexdigest() for k,v in files.items()},lengths=counts,
                runtime=sha(python),observed=sha(session/'optical.csv'))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('session',type=Path)
    cli.add_argument('--python',type=Path)
    cli.add_argument('--camera',type=Path)
    cli.add_argument('--save',type=Path)
    opt=cli.parse_args()
    default='optic5' if (opt.session/'device.txt').is_file() else 'portable3'
    data=submit(opt.session.resolve(),(opt.python or WORK/default/'python.exe').resolve(),(opt.camera or opt.session/'inference').resolve())
    print(data,flush=True)
    if opt.save:
        with opt.save.open('x',encoding='ascii') as f:json.dump(data,f,indent=2,sort_keys=True)
