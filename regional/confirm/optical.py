"""Produce both sets of 128-tick image measurements. No body or pose labels."""
import argparse
import io
import csv
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from trial import REG,PLAN,WORK,ensure,digest,read,locked,records
sys.path.insert(0,str(REG/'sight'))
from direction import Station,Settings,Duplicate,Replay,Camera,Packet,TRIAL_LIMIT,PACK
import numpy as np

FIELDS='span valid gap pairs_f in_f out_f stock_f stopped_f speed_f quality_f pairs_b in_b out_b stock_b stopped_b speed_b quality_b'.split()
METER='packet.csv'


def pair(folder,keys,cfg,predictions=None):
    if predictions is None:predictions=folder/'predictions'
    dest=io.StringIO(newline='')
    output=csv.writer(dest,lineterminator='\n')
    output.writerow(['clip','frame','time','edits',*[h+'_'+k for h in ('base','slow') for k in FIELDS]])
    plan=read(REG/'sight/matrix.json')
    spec=read(predictions/'run.json')
    ensure(spec['model']==plan['model_sha']==cfg['weights'] and spec.get('device','cpu')=='cpu'
        and spec['threads']==cfg['threads'] and spec['kind']=='lens','model drift')
    setup=Settings(plan['high'],plan['low'],outer=TRIAL_LIMIT)
    lookup={w['key']:w for w in spec['captures']}
    for key in keys:
        info=lookup[key]
        archive=predictions/(key+'.npz')
        shutter=folder/'corpus/camera'/key/'mount.csv'
        ensure(digest(archive)==info['output'] and digest(shutter)==info['sha_mount'],'altered observations')
        orig,trial=Station(setup),Station(setup)
        orig.track=Duplicate(setup)
        trial.track=Replay(orig.track)
        with np.load(archive,allow_pickle=False) as src:
            times,offsets,boxes=(src[k] for k in ('times','offsets','boxes'))
            ensure(len(times)==info['frames'] and len(offsets)==len(times)+1 and
                offsets[0]==0 and offsets[-1]==len(boxes) and np.all(offsets[1:]>=offsets[:-1]),'coverage')
            for i,(tick,row) in enumerate(zip(times,records(shutter),strict=True)):
                ensure(i==int(row['frame']) and tick==float(row['time']),'shutter clock')
                stamp=Packet.from_bytes(Packet(i,float(tick),Camera.at(row)).header())
                data=boxes[offsets[i]:offsets[i+1]]
                a,b=[PACK.unpack(PACK.pack(*eye.read(stamp,data,True))) for eye in (orig,trial)]
                output.writerow([key,i,tick,orig.track.source.edits,*a,*b])
    return dest.getvalue().encode('ascii')


def run(name,write):
    cfg=locked()
    base=WORK/name
    shots=[s.split(',')[0] for s in cfg['batch'][1:]]
    saved=read(base/'predictions/run.json')
    ensure([r['key'] for r in saved['captures']]==shots,'wrong camera batch')
    raw=pair(base,shots,cfg)
    path=base/METER
    if write and not path.exists():
        with path.open('xb') as w:w.write(raw)
    ensure(path.read_bytes()==raw,'different directional measurements')
    print('Checked',raw.count(b'\n')-1,'packet pairs')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--write',action='store_true')
    a=p.parse_args()
    run(a.name,a.write)
