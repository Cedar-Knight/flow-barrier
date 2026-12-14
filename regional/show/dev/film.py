"""Join two verified 30 Hz in-game recordings without inserting frames."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

if __package__:
    from ..verify import check, check_session, verify_film
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from verify import check, check_session, verify_film

FPS = 30


def digest(path):
    with path.open('rb') as f:
        sha = hashlib.sha256()
        for block in iter(lambda: f.read(4*1024*1024), b''):
            sha.update(block)
    return sha.hexdigest()


def stamp(t):
    ms = round(t * 1000 / FPS)
    return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}'


def movie_part(session, morning, base):
    rounds = check_session(session)
    r, = rounds
    config, = r['setup']
    check(config['profile'] == ('Morning' if morning else 'Evening') and
          config['policy']=='Pair' and config['mechanism']=='Spine', 'wrong scene')
    log = (session/'session.log').read_text(encoding='utf8')
    size = re.search(r'RECORD (\d+x\d+) frames=', log).group(1)
    w,h = map(int,size.split('x'))
    raw = session/'frames.rgb'
    count, phases = verify_film(session/'frames.csv', rounds)
    check(raw.stat().st_size == w*h*3*count, 'recording size')
    peak = 'AM' if morning else 'PM'
    direction = 'inbound' if morning else 'outbound'
    titles = ['Start', 'Matched roads', 'Drain the lane', 'Move the barrier',
              'Check direction', 'Three lanes '+direction, 'Close the borrowed lane',
              'Return the barrier', 'Verify restoration', 'Two lanes each way', 'Results']
    a,b = r['result']
    saving = (1-b['total_frames']/a['total_frames'])*100
    words = ['The '+direction+' peak. Two roadside counters, one shared lane.',
             'The same requests enter each test. Fixed lanes are above, adaptive lanes below.',
             'Close the lane and wait for two independent occupancy checks.',
             'Powered wheels shift the ends. The 68 linked sections follow.',
             'The original three road segments reverse. The gate stays closed.',
             f'Three lanes now run {direction}. Watch the two entry queues.',
             'Peak demand has eased. Stop admissions to the borrowed lane.',
             'Both end units return the barrier to the centre.',
             'Recheck the original direction and confirm that the lane is clear.',
             'Both directions have two lanes again.',
             f"{a['trips']} trips per road. Time saved per trip was {saving:+.1f}%, including entry delay."]
    check(len(phases)==len(titles), 'chapter and cue count')
    chapters = []
    for j, (phase, offset, frame) in enumerate(phases):
        end = phases[j+1][1] if j+1<len(phases) else count
        check(end > offset, 'empty chapter')
        chapters.append(dict(title=f'{peak} / '+titles[j], session=session.name, phase=phase,
                             start=base+offset, end=base+end, sim_frame=frame, line=words[j]))
    return raw, size, count, chapters


def run(args, part=movie_part, title='Tidal 2 | Reversible lanes'):
    path = args.out.resolve()
    path.parent.mkdir(parents=True,exist_ok=True)
    work = args.work.resolve()
    if path.exists():
        raise FileExistsError(path)
    work.mkdir(parents=True,exist_ok=False)
    n, chapters, sources = 0, [], []
    inputs = []
    for index, s in enumerate((args.am, args.pm)):
        data, size, count, items = part(s, index==0, n)
        if index:
            check(sources[0]['size'] == size, 'unequal dimensions')
        n += count
        chapters += items
        sources.append(dict(session=s.name, frames=count, size=size, rgb_sha256=digest(data),
                            table_sha256=digest(s/'frames.csv')))
        inputs += ['-f','rawvideo','-pixel_format','rgb24','-video_size',size,
                   '-framerate',str(FPS),'-i',str(data.resolve())]
    meta = work/'chapters.ffmeta'
    subs = work/'English.srt'
    lines = [';FFMETADATA1','title='+title,'artist=Tidal']
    subtitles=[]
    # Omit captions on very short drainage intervals. Longer chapters get a short cue.
    for c in chapters:
        lines += ['[CHAPTER]','TIMEBASE=1/30',f"START={c['start']}",f"END={c['end']}",'title='+c['title']]
        if c['end']-c['start'] < 42:
            continue
        subtitles += [str(len(subtitles)//4+1),
                      stamp(c['start'])+' --> '+stamp(min(c['end'],c['start']+180)-1),c['line'],'']
    meta.write_text('\n'.join(lines)+'\n',encoding='ascii')
    subs.write_text('\n'.join(subtitles)+'\n',encoding='ascii')
    common = [str(args.encoder),'-v','error','-xerror','-nostdin','-hide_banner']
    cmd=common+['-n',*inputs,'-f','ffmetadata','-i',str(meta),'-i',str(subs),
        '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0,vflip[film]',
        '-map','[film]','-map','3:s:0','-map_metadata','2','-map_chapters','2',
        '-fps_mode:v','passthrough','-enc_time_base:v','1:30','-an','-c:v','libx264','-threads','6',
        '-preset','fast','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',
        '-c:s','mov_text','-metadata:s:s:0','language=eng','-disposition:s:0','0',str(path)]
    subprocess.run(cmd,check=True)
    scan=subprocess.check_output(common+['-i',str(path),'-map','0:v:0','-progress','pipe:1',
                                          '-nostats','-f','null','-'],text=True)
    decoded=int(re.findall(r'^frame=(\d+)',scan,re.M)[-1])
    check(decoded==n and 'progress=end' in scan,'frame count changed')
    metadata=subprocess.check_output(common+['-i',str(path),'-f','ffmetadata','pipe:1'],text=True)
    check(metadata.count('[CHAPTER]')==len(chapters) and
          all('title='+c['title'] in metadata for c in chapters), 'chapter mismatch')
    exported=subprocess.check_output(common+['-i',str(path),'-map','0:s:0','-f','srt','pipe:1'],text=True)
    check(all(row in exported for row in subtitles[2::4]), 'subtitle mismatch')
    stills = {}
    for filename,phase,position in [('wheel',3,.205),('curve',3,.67),('traffic',5,.475),('return',7,.53)]:
        ch=chapters[phase]
        frame=round(ch['start']+position*(ch['end']-ch['start']))
        target=work/(filename+'.png')
        subprocess.run(common+['-n','-ss',str(frame/FPS),'-i',str(path),'-map','0:v:0','-frames:v','1',
                               '-update','1',str(target)],check=True)
        stills[filename]=dict(encoded_frame=frame,seconds=frame/FPS,sha256=digest(target))
    out=dict(file=path.name, clip_sha256=digest(path), fps=FPS, decoded=decoded,
             size=size, seconds=n/FPS, sources=sources, chapters=chapters, stills=stills)
    (work/'movie.json').write_text(json.dumps(out,indent=2)+'\n',encoding='ascii',newline='\n')
    print(path, 'verified frames', n, 'seconds', round(n/FPS,3), 'sha256',out['clip_sha256'])


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for arg in ('am','pm','work','out'):
        ap.add_argument(arg,type=Path)
    ap.add_argument('--encoder',default='ffmpeg')
    run(ap.parse_args())
