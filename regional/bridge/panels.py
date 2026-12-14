"""Export the middle exposure of both views. Verify every RGB byte.

The rehearsal exercises extraction on two development recordings. Its
images are written outside the publication directory and cannot be used
by the brief.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from experiment import HERE,ROOT,WORK,VISION,OUT,LOCK,digest,read,ensure
from recheck import compile_metrics,rows
sys.path.insert(0,str(HERE.parent/'report'))
import stills


def extract(ffmpeg,rehearse):
    if rehearse:
        corpus=ROOT/'build/regional/vision/corpus'
        target=WORK/'panels-test'
        sources=[(k,[k]) for k in ('garden01','garden03')]
        hashes={(r['sequence'],int(r['frame'])):r['rgb_sha256'] for r in rows(VISION/'evidence/frames.csv')}
    else:
        report=read(OUT/'summary.json')
        ensure(report==compile_metrics(OUT),'recheck failed')
        target=HERE/'figures'
        corpus=WORK/report['name']/'corpus'
        sources=[(k['id'],[k['high'],k['low']]) for k in read(LOCK)['pairs'][:2]]
        hashes={(r['clip'],int(r['frame'])):r['sha256'] for r in rows(corpus/'digests.csv')}
    target.mkdir(parents=True,exist_ok=True)
    stills.TARGET=target
    results=[]
    for location,views in sources:
        clocks=[]
        for k in views:
            view=corpus/'camera'/k
            mounts=list(rows(view/'mount.csv'))
            source=view/'rgb.raw'
            info=read(corpus/'score'/k/'summary.json')
            ensure(info['sha_rgb']==digest(source) and len(mounts)==info['frames'],'source mismatch')
            i=len(mounts)//2
            camera=stills.Camera.at(mounts[i])
            time=float(mounts[i]['time'])
            clocks.append(time)
            ensure(int(mounts[i]['frame'])==i,'unordered exposure')
            stem='paired-'+k
            sha=stills.image(ffmpeg,['-f','rawvideo','-video_size','640x360','-pixel_format','rgb24',
                  '-skip_initial_bytes',str(i*stills.BYTES),'-i',str(source),'-vf','vflip'],stem)
            proof=stills.confirm(ffmpeg,stem+'.png',source,i)
            ensure(proof==hashes[k,i],'RGB changed')
            results.append(dict(key=k,location=location,clock=time,frame=i,still=stem+'.png',sha=sha,
                            pitch=camera.pitch,height=camera.height,original=proof,source=info['sha_rgb'],
                            gates=camera.project([[0,0,20],[0,0,30]])[:,1].tolist()))
            print(k,i,time,sha)
        ensure(len(set(clocks))==1,'not simultaneous')
    doc=target/'panels.json'
    if doc.exists():ensure(read(doc)==results,'existing panels differ')
    else:
        with doc.open('x',encoding='ascii',newline='\n') as f:
            json.dump(results,f,indent=2,sort_keys=True,allow_nan=False)
            f.write('\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ffmpeg',required=True,type=Path)
    p.add_argument('--rehearse',action='store_true')
    args=p.parse_args()
    extract(args.ffmpeg,args.rehearse)
