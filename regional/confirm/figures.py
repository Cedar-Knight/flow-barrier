"""Verify and save the two simultaneous mid-sequence frames at the top-ranked site."""
import argparse
from pathlib import Path
import sys
from trial import HERE,REG,WORK,OUTPUT,locked,digest,read,ensure,put,records,encode
sys.path.insert(0,str(REG/'report'))
import stills


def extract(ffmpeg):
    cfg=locked()
    result=read(OUTPUT/'summary.json')
    site=cfg['pairs'][0]
    corpus=WORK/result['name']/'corpus'
    shots=[]
    files={(r['clip'],int(r['frame'])):r['sha256'] for r in records(corpus/'digests.csv')}
    stills.TARGET=HERE/'figures'
    stills.TARGET.mkdir(exist_ok=True)
    for arm in ('high','low'):
        key=site[arm]
        view=corpus/'camera'/key
        metadata=records(view/'mount.csv')
        i=len(metadata)//2
        source=view/'rgb.raw'
        ensure(i==256 and int(metadata[i]['frame'])==i and
               digest(source)==read(corpus/'score'/key/'summary.json')['sha_rgb'],'camera feed')
        cam=stills.Camera.at(metadata[i])
        stem='sixth-'+key
        checksum=stills.image(ffmpeg,['-f','rawvideo','-video_size','640x360','-pixel_format','rgb24',
                  '-skip_initial_bytes',str(i*stills.BYTES),'-i',str(source),'-vf','vflip'],stem)
        sha=stills.confirm(ffmpeg,stem+'.png',source,i)
        ensure(sha==files[key,i],'different RGB')
        shots.append(dict(key=key,clock=float(metadata[i]['time']),frame=i,still=stem+'.png',sha=checksum,
             pitch=cam.pitch,height=cam.height,original=sha,gates=cam.project([[0,0,20],[0,0,30]])[:,1].tolist()))
    ensure(shots[0]['clock']==shots[1]['clock'],'different clocks')
    put(stills.TARGET/'frames.json',encode(shots))
    print([(s['key'],s['original']) for s in shots])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ffmpeg',type=Path,required=True)
    extract(p.parse_args().ffmpeg)
