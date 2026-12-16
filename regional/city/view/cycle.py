"""Encode the same city and corridor on both sides at every historical timestamp."""
import argparse
import os
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import cv2
import numpy as np

from encode import ROOT,FFMPEG,select_frame,H,W
from review import audit,data,rows,EVID,RUNS,write_csv,to_json,digest,check
import direction_check
import whole_check
sys.path.insert(0,str(EVID.parent/'checks'))
import cycle_ledger

PAIR='long04-shadow05'
SOURCE=['shadow05','long04']
SEQ=[255]*20+list(range(255))+[255]*25
LINES=(47,41,32)
WIDTH,HEIGHT=2560,1440


def compose(images):
    """Keep map pixels at native scale. Only shorten the empty timeline track."""
    result=np.empty((HEIGHT,WIDTH,3),dtype='u1')
    for side in range(2):
        wide,road=images[side],images[side+2]
        half=result[:,1280*side:1280*(side+1)]
        half[:804]=wide[:804,:1280]
        half[804:808]=LINES
        half[808:1344]=road[110:646,320:]
        half[1344:,:300]=wide[804:,:300]
        half[1344:,300:980]=cv2.resize(wide[804:,300:1300],(680,96),interpolation=cv2.INTER_AREA)
        half[1344:,980:]=wide[804:,1300:]
    result[:,1278:1282]=LINES
    return result


def panels(raw,j):
    return [raw[j+side*256,::-1,:,::-1] for side in range(4)]


def coverage(folder,out):
    lab=audit(folder)
    check(lab['mode']=='View' and (folder/'capture.txt').read_text().strip()=='Cycle','Wrong capture')
    records,count,study=data(folder)
    home=EVID/'view'/PAIR
    total,tick=whole_check.inspect(folder,home,records)
    check(tick==32768 and count==1222 and len(study)==4 and total[2,tick]['observed']==1193,'Coverage')
    log=(folder/'survey.log').read_text(encoding='utf8')
    for k in ['Replay controls OK clicks=6','Transport OK stages=','Change map OK lock seek focus',
              'Overview controls OK clock lock start modes','Replay finished count=1024']:
        check(k in log,'Missing exercise '+k)
    clock=' '.join(map(str,cycle_ledger.actions(home)))
    check((folder/'intervention.txt').read_text().strip()==clock and 'Admission clock '+clock in log
          and 'Transport OK stages=9 ' in log,'Clock markers')
    directions=direction_check.verify(home,EVID/'street'/PAIR,folder,SOURCE)
    check(directions['file']==digest(folder/'directions.csv') and
          'Directional summary '+' '.join(directions['labels']) in log,'Direction summary')
    seq=list(rows(folder/'images.csv'))
    mapping,tests=cycle_ledger.rebuild(home,seq)
    raw_path=folder/'view.rgb'
    check(raw_path.stat().st_size==W*H*3*1024,'Truncated clip')
    raw=np.memmap(raw_path,dtype='u1',mode='r',shape=(1024,H,W,3))
    gap=255
    worst=0.
    stills=0
    for j in range(256):
        group=panels(raw,j)
        cell=group[0][642:699,144:297,:].astype(float)
        for k,img in enumerate(group):
            i=256*k+j
            gap=min(gap,select_frame(img,k%2))
            diff=float(np.abs(cell-img[642:699,144:297,:]).mean())
            check(diff<4,f'Direction display mismatch {i}')
            worst=max(worst,diff)
            if j not in (177,255):continue
            check(np.array_equal(img,cv2.imread(str(folder/f'view-{i}.png'))),f'Still mismatch {i}')
            stills+=1
    shutil.copyfile(folder/'direction-check.csv',out/'direction-check.csv')
    write_csv(out/'images.csv',list(seq[0]),[list(r.values()) for r in seq])
    write_csv(out/'mapping.csv',cycle_ledger.FIELDS,mapping)
    meta=dict(run=folder.name,sources=SOURCE,maps=digest(home/'maps.json'),overview=digest(home/'overview.json'),
              directions=directions['file'],direction_readback=directions['display'],images=digest(out/'images.csv'),
              native_log=digest(folder/'images.csv'),mapping=digest(out/'mapping.csv'),audit=tests,
              raw_sha256=digest(raw_path),windows=255,native=len(raw),
              stills=stills,min_tab_gap=round(gap,4),max_direction_mae=round(worst,6))
    return raw,meta

def encode(raw,path,encoder):
    args=[str(encoder),'-nostdin','-hide_banner','-v','error','-f','rawvideo','-pixel_format','bgr24',
          '-video_size','2560x1440','-framerate','5','-i','pipe:0','-vf','fps=25','-an',
          '-vcodec','libx264','-threads','3','-preset','veryfast','-crf','15',
          '-pix_fmt','yuv420p','-movflags','+faststart',str(path)]
    with subprocess.Popen(args,stdin=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        with proc.stdin:
            summary=compose(panels(raw,255))
            for j in SEQ:
                image=summary if j==255 else compose(panels(raw,j))
                proc.stdin.write(memoryview(image))
        check(proc.wait()==0,'Encoding failed')


def clock_descriptor(bgr,offset=0):
    # Source-frame numerals. Match each decoded HUD to the nearest of all
    # 256 uncompressed clock labels. Global errors alone miss a one-step slip.
    sample=bgr[181:207,35+offset:236+offset]
    gray=cv2.cvtColor(sample,cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray,(100,13),interpolation=cv2.INTER_AREA).astype('f').ravel()


def clock_index(raw):
    ref=np.array([clock_descriptor(raw[j,::-1,:,::-1]) for j in range(256)])
    check(np.unique(ref,axis=0).shape[0]==256,'Duplicate historical clock')
    return ref


def validate(raw,path):
    cap=cv2.VideoCapture(str(path))
    check(cap.isOpened() and abs(cap.get(cv2.CAP_PROP_FPS)-25)<.0001,'Wrong movie rate')
    peak=jitter=decoded=0
    ref_clock=clock_index(raw)
    ratio=0.
    regions=[]
    for offset in (0,1280):
        for y0,y1,x0,x1 in ((32,740,24,311),(0,804,320,1278),(808,1344,2,1278),
                            (1346,1440,300,980),(1346,1440,3,290),(1346,1440,980,1278)):
            regions.append((slice(y0,y1),slice(offset+x0,offset+x1)))
    try:
        for j in SEQ:
            target=compose(panels(raw,j))
            for _ in range(5):
                ok,img=cap.read()
                check(ok and img.shape==target.shape,f'Missing decoded frame {decoded}')
                err=abs(cap.get(cv2.CAP_PROP_POS_MSEC)-40*decoded)
                check(err<.2,f'Movie timing {decoded}')
                jitter=max(err,jitter)
                labels=np.array([clock_descriptor(img,offset) for offset in (0,1280)])
                distance,idx=cv2.batchDistance(labels,ref_clock,cv2.CV_32F,normType=cv2.NORM_L2SQR,K=2)
                check((idx[:,0]==j).all() and (distance[:,0]<distance[:,1]).all(),f'Wrong on-screen clock {decoded}')
                ratio=max(ratio,float(np.max(distance[:,0]/distance[:,1])))
                for slices in regions:
                    ref=target[slices]
                    mae=cv2.norm(img[slices],ref,cv2.NORM_L1)/ref.size
                    check(mae<8,f'Panel error at frame {decoded}')
                    peak=max(peak,mae)
                decoded+=1
        check(decoded==1500 and not cap.read()[0],'Unexpected last frame')
    finally:cap.release()
    return dict(decoded=decoded,seconds=60,fps=25,width=WIDTH,height=HEIGHT,worst_region_mae=round(peak,5),
                max_time_error_ms=round(jitter,7),panels=len(regions)*decoded,
                clock_labels=decoded*2,max_clock_ratio=round(ratio,6))


def render(folder,encoder):
    cv2.setNumThreads(1)
    evidence=EVID/'view'/folder.name
    evidence.mkdir(exist_ok=True)
    path=ROOT/'output/Tidal-City-Cycle.mp4'
    player=json.loads((EVID/'view/current.json').read_text())
    check([player['control'],player['trial']]==SOURCE and player.get('overview'),'Wrong active pair')
    check(digest(folder/'direction-check.csv')==digest(EVID/'view'/player['overview']/'direction-check.csv'),
          'Active player direction labels changed')
    with tempfile.TemporaryDirectory(dir=path.parent,prefix='.cycle-') as work:
        out=Path(work)
        raw,details=coverage(folder,out)
        print('Readback passed',details['audit'],flush=True)
        temp=out/path.name
        encode(raw,temp,encoder)
        details.update(validate(raw,temp))
        details.update(encoder_sha256=digest(encoder),video_sha256=digest(temp))
        to_json(out/'cycle.json',details)
        for filename in ('images.csv','mapping.csv','direction-check.csv','cycle.json'):
            os.replace(out/filename,evidence/filename)
        cycle_ledger.validate(EVID/'view',temp,player)
        os.replace(temp,path)
        print(path,details['worst_region_mae'],details['max_time_error_ms'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run')
    p.add_argument('--encoder',type=Path,default=FFMPEG)
    args=p.parse_args()
    check(args.run.isalnum(),'Run label')
    render(RUNS/args.run,args.encoder)
