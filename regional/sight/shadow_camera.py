"""Recreate single-camera game packets using city detections and mount clocks only."""
import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import struct
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'vision'))
import numpy as np
from frames import Packet,FIELDS
from optics import Camera
from worker import Station, Settings, TRIAL_LIMIT
from tracking import Monitor
from line_watch import Watch,LIMIT

AREA=HERE.parents[1]/'build/regional/vision'
PREDICT=AREA/'predictions/units02-holdout'
SHADOW=HERE/'shadow'
DEST=SHADOW/'camera.csv'
SCHEMA='clip frame time review span valid gap pairs_f in_f out_f stock_f stopped_f speed_f quality_f pairs_b in_b out_b stock_b stopped_b speed_b quality_b'
PACK=struct.Struct('<17f')


class Observer(Monitor):
    def __init__(self,cfg):
        super().__init__(cfg)
        self.review=Watch()

    def sample(self,pkt,boxes):
        observation=super().sample(pkt,boxes)
        self.review.push(pkt.time,observation.lines)
        return observation


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def compute():
    matrix=json.loads((HERE/'matrix.json').read_bytes())
    config=json.loads((PREDICT/'run.json').read_bytes())
    lock=HERE.parent/'vision/locked.json'
    if (digest(lock)!=matrix['camera_lock'] or config['model']!=matrix['model_sha']
            or config['device']!='cpu' or TRIAL_LIMIT!=8.75):
        raise ValueError('shadow model')
    for k in ('tracking.py','worker.py','frames.py','optics.py','detect.py'):
        if digest(lock.parent/k)!=json.loads(lock.read_bytes())['source'][k]:raise ValueError(k)
    expected={prefix+f'{i:02d}' for prefix in ('dam','crew') for i in range(1,6)}
    stream=io.StringIO(newline='')
    wr=csv.writer(stream,lineterminator='\n')
    wr.writerow(SCHEMA.split())
    for spec in sorted(config['captures'],key=lambda r:r['key']):
        key=spec['key']
        expected.remove(key)
        p=PREDICT/(key+'.npz')
        q=AREA/'corpus/camera'/key/'mount.csv'
        if spec['output']!=digest(p) or spec['sha_mount']!=digest(q):raise ValueError('detector packet')
        cfg=Settings(matrix['high'],matrix['low'],outer=TRIAL_LIMIT)
        eye=Station(cfg)
        eye.track=Observer(cfg)
        with np.load(p,allow_pickle=False) as data,q.open(encoding='ascii') as f:
            times,where,boxes=[data[k] for k in ('times','offsets','boxes')]
            entries=csv.DictReader(f)
            if tuple(entries.fieldnames)!=FIELDS or len(times)!=spec['frames'] or len(where)!=len(times)+1:
                raise ValueError('capture inventory')
            if not (where[0]==0 and np.all(where[1:]>=where[:-1]) and where[-1]==len(boxes)):
                raise ValueError('lost detection')
            for i,(tick,r) in enumerate(zip(times,entries,strict=True)):
                if i!=int(r['frame']) or tick!=float(r['time']):raise ValueError('wrong clock')
                stamp=Packet.from_bytes(Packet(i,float(tick),Camera.at(r)).header())
                packet=eye.read(stamp,boxes[where[i]:where[i+1]],True)
                wr.writerow([key,i,tick,int(LIMIT in eye.track.review.first),*PACK.unpack(PACK.pack(*packet))])
    if expected:raise ValueError('missing city clips')
    return stream.getvalue().encode('ascii')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write',action='store_true')
    args=cli.parse_args()
    data=compute()
    if args.write and not DEST.is_file():
        SHADOW.mkdir(exist_ok=True)
        with DEST.open('xb') as f:f.write(data)
    if data!=DEST.read_bytes():raise ValueError('different camera records')
    print(data.count(b'\n')-1,'city packets checked against archived detections')
