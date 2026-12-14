"""Offline, post-hoc motion memory test. Reads detections and pose only."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from shadow_camera import AREA,Settings,Station,Monitor,Camera,Packet,FIELDS,TRIAL_LIMIT,PACK,HERE,SHADOW,digest
import argparse
import csv
import io
import json
import numpy as np

DEST=SHADOW/'motion.csv'


class History(Monitor):
    def __init__(self,settings):
        super().__init__(settings)
        self.state={}
        self.edits=0

    def sample(self,pkt,boxes):
        original=super().sample(pkt,boxes)
        # Track tokens exist only while this particular tracker sees the car.
        previous=self.state
        self.state={}
        for obj in self.local:
            low,high,last=previous.get(obj.key,(obj.z,obj.z,0))
            if obj.t==pkt.time:
                if obj.z-low>=5. and obj.vz>.14:
                    last=1
                    high=obj.z
                elif high-obj.z>=5. and obj.vz<-.14:
                    last=-1
                    low=obj.z
            self.state[obj.key]=(min(low,obj.z),max(high,obj.z),last)
        out=[]
        for o in original.objects:
            last=self.state[o.key][2]
            if o.stopped and last and o.sign!=last:
                o=o._replace(sign=last)
                self.edits+=1
            out.append(o)
        return original._replace(objects=out)


class Duplicate(Monitor):
    def __init__(self,settings):
        super().__init__(settings)
        self.source=History(settings)

    def sample(self,pkt,boxes):
        # Reuse a single assignment result for both variants. Obtain the
        # original polarity directly from the unmodified local track.
        self.changed=self.source.sample(pkt,boxes)
        signs={x.key:x.sign for x in self.source.local}
        return self.changed._replace(objects=[v._replace(sign=signs[v.key]) for v in self.changed.objects])


class Replay:
    def __init__(self,track):
        self.track=track
        self.cfg=track.cfg

    def sample(self,pkt,boxes):
        return self.track.changed


def compute():
    cfg=json.loads((HERE/'matrix.json').read_bytes())
    lock=json.loads((HERE.parent/'vision/locked.json').read_bytes())
    if TRIAL_LIMIT!=8.75 or cfg['camera_lock']!=digest(HERE.parent/'vision/locked.json'):
        raise ValueError('camera mismatch')
    for file in ('worker.py','tracking.py','optics.py','frames.py'):
        if digest(HERE.parent/'vision'/file)!=lock['source'][file]:raise ValueError(file)
    directory=json.loads((HERE.parent/'vision/evidence/audit.json').read_bytes())['checks']
    stream=io.StringIO(newline='')
    writer=csv.writer(stream,lineterminator='\n')
    writer.writerow(['clip','frame','time','edits',*[p+s for p in ('base_','slow_') for s in (
        'span valid gap pairs_f in_f out_f stock_f stopped_f speed_f quality_f pairs_b in_b out_b stock_b stopped_b speed_b quality_b').split()]])
    for group,ref in [('units02-dev','units02-wide'),('units02-holdout','units02-holdout')]:
        folder=AREA/'predictions'/group
        spec=json.loads((folder/'run.json').read_bytes())
        if spec['model']!=cfg['model_sha'] or digest(folder/'run.json')!=directory[ref]['cache']:raise ValueError(group)
        for row in spec['captures']:
            key=row['key']
            source=folder/(key+'.npz')
            meta=AREA/'corpus/camera'/key/'mount.csv'
            if row['output']!=digest(source) or row['sha_mount']!=digest(meta):raise ValueError(key)
            setup=Settings(cfg['high'],cfg['low'],outer=TRIAL_LIMIT)
            a=Station(setup);b=Station(setup)
            a.track=Duplicate(setup)
            b.track=Replay(a.track)
            with np.load(source,allow_pickle=False) as table,meta.open(encoding='ascii') as f:
                times,offsets,boxes=(table[k] for k in ('times','offsets','boxes'))
                for i,(tick,meta_row) in enumerate(zip(times,csv.DictReader(f),strict=True)):
                    if i!=int(meta_row['frame']) or tick!=float(meta_row['time']):raise ValueError('timestamp')
                    shot=Packet.from_bytes(Packet(i,float(tick),Camera.at(meta_row)).header())
                    data=boxes[offsets[i]:offsets[i+1]]
                    pair=[PACK.unpack(PACK.pack(*x.read(shot,data,True))) for x in (a,b)]
                    writer.writerow([key,i,tick,a.track.source.edits,*pair[0],*pair[1]])
    return stream.getvalue().encode('ascii')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    args=parser.parse_args()
    out=compute()
    if args.write and not DEST.is_file():
        with DEST.open('xb') as f:f.write(out)
    if DEST.read_bytes()!=out:raise ValueError('mismatch')
    print('Verified',out.count(b'\n')-1,'motion packet pairs')
