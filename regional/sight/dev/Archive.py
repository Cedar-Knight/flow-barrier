"""Lossless local archives for the task's raw RGB captures.

Run only after a complete native test. Verify the decoded bytes against the
original before allowing compaction. A hard-linked readback, if present,
is removed only after the verified copy exists and only for this session.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from verify import WORK,ROOT,check,sha,rows
import hashlib

BYTES=640*360*3
FF=next((ROOT/'build/demo/encoder/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'),None)


def ffmpeg(args):
    if not FF:raise FileNotFoundError('Set --ffmpeg to the FFmpeg executable')
    return subprocess.run([str(FF),'-hide_banner','-nostdin','-v','error','-n',*map(str,args)],
           text=True,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
           check=True,timeout=900).stdout.strip()


def write_clip(raw,dest,threads=2):
    ffmpeg(['-f','rawvideo','-pixel_format','rgb24','-video_size','640x360','-framerate','10',
            '-i',raw,'-vf','vflip','-an','-c:v','libx264rgb','-threads',threads,'-crf','0',
            '-preset','veryfast','-g','50','-metadata',
            'comment=Lossless exposure sequence. Frame rate is for preview only. Use the original clock for analysis.',dest])


def verify_video(dest,reference):
    result=ffmpeg(['-threads','2','-i',dest,'-an','-vf','vflip','-pix_fmt','rgb24',
                   '-f','hash','-hash','sha256','-'])
    check(result.lower()=='sha256='+reference,'Lossless RGB mismatch '+str(dest))


def restore(video,target,expected):
    check(not target.exists(),'Restore target exists')
    ffmpeg(['-threads','2','-i',video,'-an','-vf','vflip','-pix_fmt','rgb24','-f','rawvideo',target])
    check(sha(target)==expected,'Restored bytes changed')


def seal(session,compact=False,unpack=False):
    path=(WORK/session).resolve()
    check(path.parent==WORK.resolve() and re.fullmatch(r'[a-zA-Z0-9_-]+',session) and path.name==session,
          'Local, dedicated test directory required')
    check((path/'launch.txt').read_text(encoding='ascii').strip()=='TidalSight.v3' and
          'Exit dedicated session' in (path/'session.log').read_text(encoding='utf-8-sig') and
          (path/'sensor-audit.txt').is_file(),'Not a completed instrumented session')
    if compact:check((path/'verified.json').exists(),'Complete numeric audit before compacting')
    samples={}
    for r in rows(path/'optical.csv'):
        addr=int(r['round']),int(r['site'])
        check(samples.get(addr,0)==int(r['frame']),'Broken sequence')
        samples[addr]=int(r['frame'])+1
    note=path/'films.json'
    data=json.loads(note.read_text()) if note.is_file() else {}
    grouped={}
    check(not (compact and unpack),'Exclusive modes')
    for (rnd,site),length in samples.items():
        src=path/f'camera-{rnd}-{site}.raw';dst=src.with_suffix('.mkv')
        check(src.resolve().parent==path and dst.resolve().parent==path,'Unexpected real path')
        key=dst.name
        existing=data.get(key)
        if existing:
            check(existing['compressed']==sha(dst) and existing['frames']==length,'Changed archive')
            digest=existing['rgb']
            if unpack and not src.exists():restore(dst,src,digest)
            if src.exists():check(sha(src)==digest,'Source changed')
        else:
            check(src.stat().st_size==BYTES*length,'Length')
            digest=sha(src)
            if not dst.exists():write_clip(src,dst)
        verify_video(dst,digest)
        grouped[key]=dict(frames=length,rgb=digest,compressed=sha(dst),size=dst.stat().st_size)
        print(key,length,grouped[key]['size'],digest[:12],flush=True)
    check(grouped,'No exposures')
    if not note.exists():
        with note.open('x',encoding='ascii',newline='\n') as f:
            json.dump(grouped,f,indent=2,sort_keys=True);f.write('\n')
    check(json.loads(note.read_text())==grouped,'manifest')
    for rnd,site in samples:
        src=path/f'camera-{rnd}-{site}.raw'
        mirror=WORK/'readbacks'/session/'camera'/('r%02ds%d'%(rnd,site))/'rgb.raw'
        check(mirror.resolve()==mirror.absolute() and src.resolve()==src.absolute(),'No redirected copies')
        if unpack and not mirror.exists() and (mirror.parent/'mount.csv').is_file():os.link(src,mirror)
        if compact and src.is_file():
            check(sha(src)==grouped[src.with_suffix('.mkv').name]['rgb'],'Source mutation')
            if mirror.is_file():
                check(os.path.samefile(mirror,src),'Different readback archive')
                mirror.unlink()
            src.unlink()
    print(session,'verified',sum(samples.values()),'packets',sum(q['size'] for q in grouped.values()),'bytes',flush=True)


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('session',nargs='+')
    args.add_argument('--compact',action='store_true')
    args.add_argument('--unpack',action='store_true')
    args.add_argument('--ffmpeg',type=Path)
    opts=args.parse_args()
    if opts.ffmpeg:FF=opts.ffmpeg
    for fn in opts.session:seal(fn,opts.compact,opts.unpack)
