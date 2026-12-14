"""Export fixed mid-clip pixels and projected road limits for the PDF.

The still is from the original-height view with most parking observations in
the broad band. Use survey rank as the tiebreaker. This figure rule is for
illustration only and does not change any observation score.
"""
import argparse
import sys
from pathlib import Path
from plan_road import HERE,OUT,REG,BASE,read,records,ensure,put,digest,encode

sys.path.insert(0,str(REG/'report'))
import stills


def capture(area,ff):
    config=read(HERE/'layout.json')
    report=read(OUT/(area+'.json'))
    meta=read(REG/area/'layout.json')
    keys=[r['high'] for r in meta['pairs']]
    key=max(keys,key=lambda k:report['sites'][k]['parking_samples'])
    base=BASE/area/report['name']/'corpus'
    source=base/'camera'/key
    table=records(source/'mount.csv')
    idx=256
    frame=table[idx]
    raw=source/'rgb.raw'
    ensure(int(frame['frame'])==idx and digest(raw)==read(base/'score'/key/'summary.json')['sha_rgb'],'footage')
    camera=stills.Camera.at(frame)
    stem='parking-'+key
    checksum=stills.image(ff,['-f','rawvideo','-video_size','640x360','-pixel_format','rgb24',
                  '-skip_initial_bytes',str(idx*stills.BYTES),'-i',str(raw),'-vf','vflip'],stem)
    original=stills.confirm(ff,stem+'.png',raw,idx)
    inventory=[r['sha256'] for r in records(base/'digests.csv') if r['clip']==key and int(r['frame'])==idx]
    ensure(inventory==[original],'original pixels')
    def outline(half):
        xyz=[[side*half,0,dist] for side,dist in [(-1,14),(-1,40),(1,40),(1,14),(-1,14)]]
        return camera.project(xyz)[:,:2].round(4).tolist()
    road=config['bands'][area][key]
    return dict(area=area,clip=key,segment=report['sites'][key]['segment'],frame=idx,
                sha=checksum,original=original,still=stem+'.png',road=outline(road),base=outline(8.75),
                width=road*2,time=frame['time'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ffmpeg',type=Path,required=True)
    parser.add_argument('area',choices=('confirm','curb'))
    opt=parser.parse_args()
    stills.TARGET=HERE/'figures'
    stills.TARGET.mkdir(exist_ok=True,parents=True)
    item=capture(opt.area,opt.ffmpeg)
    put(stills.TARGET/(opt.area+'.json'),encode(item))
    print(item['clip'],item['sha'])
