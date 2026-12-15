"""Encode the native traffic layer and verify the unedited presentation clock."""
import argparse
from pathlib import Path
import subprocess
import os
import cv2
import numpy as np
from review import check,review,RUNS,EVID,to_json,digest

ROOT=EVID.parents[2]
FFMPEG=ROOT/'build/demo/encoder/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe'
H,W=900,1600
FPS=24

def select_frame(image,side):
    check(image.shape==(H,W,3) and side in range(3),'Invalid whole-map comparison')
    levels=[float(image[147:171,a:b,0].mean()) for a,b in ((42,115),(128,212),(223,291))]
    gap=levels[side]-max(v for k,v in enumerate(levels) if k!=side)
    check(gap>30,'Selected tab does not agree with source data')
    return gap

def full_sequence(raw,folder,meta):
    from whole_check import split_capture
    check(meta['group']=='A/B' and meta['renders']==576 and meta['anchor']==32768 and
          len(meta['breakdown'])==2 and meta['directions']['cells']==1024,'Missing observer evidence')
    reference=cv2.imread(str(folder/'view-72.png'))
    frames=np.memmap(raw,dtype='u1',mode='r',shape=(576,H,W,3))
    worst=255;maximum=0.
    scores=[]
    for i,row in enumerate(frames):
        frame=row[::-1,:,::-1]
        tab=i//96%3
        worst=min(worst,select_frame(frame,tab))
        # These four numerical cells are independent of the active tab.
        roi=frame[642:699,144:297,:]
        difference=np.abs(roi.astype(float)-reference[642:699,144:297,:]).mean()
        check(difference<4,'Direction values changed during full-map replay')
        maximum=max(maximum,float(difference))
        if tab==2:scores.extend(split_capture(frame,meta['totals'])['match'])
    check(len(scores)==576,'Missing category colour checks')
    return dict(clock=meta['anchor'],min_tab_gap=round(worst,3),max_direction_error=round(maximum,5),
                display_checks=len(frames),bar_checks=192,weakest_category=min(scores),
                sources=meta['sources'],overview=meta['overview'],direction_table=meta['directions']['file'])

def validate_video(path,raw,stills,N):
    cap=cv2.VideoCapture(str(path))
    check(cap.isOpened() and abs(cap.get(cv2.CAP_PROP_FPS)-FPS)<.001,'Expected 24 fps')
    ref=np.memmap(raw,dtype='u1',mode='r',shape=(N,H,W,3))
    quality=[]
    for i in range(N):
        status,frame=cap.read()
        check(status and frame.shape==(H,W,3),'Missing video frame')
        sample=ref[i,::-1,:,::-1]
        # Decoding all frames catches rotation mistakes, missing frames and bad edits.
        # Verify extra lossless native stills independently of the raw frame order.
        if i in stills:
            check(np.array_equal(cv2.imread(str(stills[i])),sample),'Native still does not match readback')
        error=cv2.norm(sample,frame,cv2.NORM_L1)/(H*W*3)
        check(error<8,f'Video deviates from native frame {i}')
        quality.append(error)
    check(not cap.read()[0],'Unexpected trailing frame')
    cap.release()
    return dict(decoded=N,seconds=N/FPS,fps=FPS,width=W,height=H,anchors=sorted(stills),
        mean_abs_byte_error=round(float(np.mean(quality)),4),max_frame_mean_error=round(max(quality),4))

def render(folder,path,encoder):
    evidence=EVID/'view'/folder.name
    details=review(folder,evidence)
    N=576 if details['group']=='A/B' else 384
    check(details['renders']==N,'Need clip mode')
    raw=folder/'view.rgb'
    check(raw.stat().st_size==N*H*W*3,'Unexpected RGB length')
    full=full_sequence(raw,folder,details) if 'overview' in details else None
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.checking.mp4')
    check(not temp.exists(),'Unexpected intermediate file')
    args=[str(encoder),'-n','-v','error','-f','rawvideo','-pixel_format','rgb24',
        '-video_size',f'{W}x{H}','-framerate',str(FPS),'-i',str(raw),'-vf','vflip','-an',
        '-c:v','libx264','-threads','4','-preset','fast','-crf','16','-pix_fmt','yuv420p',
        '-movflags','+faststart',str(temp)]
    try:
        subprocess.run(args,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        results=validate_video(temp,raw,{k:folder/f'view-{k}.png' for k in range(72,N,96)},N)
        results.update(run=folder.name,group=details['group'],video_sha256=digest(temp),
                       raw_sha256=digest(raw),encoder_sha256=digest(encoder))
        if full:
            results['full']=full
            results['capture']=digest(evidence/'view.json')
            results['frames']=digest(evidence/'images.csv')
        os.replace(temp,path)
        to_json(evidence/'video.json',results)
        print(results)
    finally:
        if temp.exists():temp.unlink()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('--out',type=Path)
    parser.add_argument('--encoder',type=Path,default=FFMPEG)
    opts=parser.parse_args()
    check(opts.run.isalnum(),'Run label')
    folder=RUNS/opts.run
    label='Review' if (folder/'overview.json').exists() else 'AB' if (folder/'trial.txt').exists() else 'AA'
    render(folder,opts.out or ROOT/'output'/f'Tidal-City-{label}.mp4',opts.encoder)
