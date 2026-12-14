"""Short fixed-rule edit of both game recordings. No created frames or retiming.

The independent archive can rederive all source intervals from frame and trip
tables without the game. Local generation also verifies the RGB files and the
encoded movie. A development smoke test uses the older regional recording in
an isolated folder.
"""
from __future__ import annotations
from bisect import bisect_left
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from replicate import ROOT,DATA,rows,read,ensure,fingerprint

FPS=30
WIDTH,HEIGHT=1600,900
BLOCK=WIDTH*HEIGHT*3
STEPS='Title Open Drain Transfer Check Open Drain Transfer Check Open Complete'.split()
PUB=ROOT/'output'
MOVIE=PUB/'Tidal-Highlights.mp4'
AREA=DATA/'highlights'


def plan(base,source):
    info=read(source)
    ensure(info['fps']==FPS and info['size']=='1600x900' and len(info['chapters'])==22,'full recording')
    edit=[];position=0;origin=0
    for side,record in enumerate(info['sources']):
        folder=base/record['session']
        scenario,peak,direction=(('Morning','AM','inbound'),('Evening','PM','outbound'))[side]
        run=folder/('run-01-'+scenario)
        items=rows(folder/'frames.csv')
        ensure(len(items)==record['frames'] and fingerprint(folder/'frames.csv')==record['table_sha256'],'original timeline')
        sections=info['chapters'][side*11:side*11+11]
        ensure([k['phase'] for k in sections]==STEPS,'wrong transition sequence')
        starts=[h['start']-origin for h in sections]
        times=[int(x['simulation_frame']) for x in items]
        for i,h in enumerate(sections):
            ensure(starts[i]>=0 and items[starts[i]]['step']==h['phase'] and h['sim_frame']==times[starts[i]],
                   'phase start')
        ensure(times==sorted(times) and times[0]==0 and times[-1]>=5376,'clip times')
        result=rows(run/'result.csv')
        ensure([a['policy'] for a in result]==['fixed','tidal'] and all(int(x['trips'])==200 for x in result),'outcome')
        saving=1-int(result[1]['total_frames'])/int(result[0]['total_frames'])
        centre=bisect_left(times,3072)
        windows=[
            ('The two roads',max(starts[1],starts[2]-66),starts[2],
             'Upper road stays fixed. Lower road responds to the '+direction+' peak.'),
            ('Lane closed',starts[2],starts[3],'Close the lane and wait for clearance.'),
            ('Barrier in motion',starts[3],starts[4],'The powered ends move 68 linked sections across the lane.'),
            ('Reversal',starts[4],starts[5],'Verify the new direction before reopening.'),
            ('New direction',starts[5],min(starts[5]+78,centre-45),'Three lanes now run '+direction+'.'),
            ('End of peak',centre-45,centre+45,'Compare the number waiting on each road as the peak ends.')]
        # The first part shows a new direction. Keep the complete restoration
        # as well for the second part. Never hide a closed interval within a move.
        if side:
            windows.extend([
                ('Close the loan',starts[6],starts[7],'Stop entry to the borrowed lane.'),
                ('Return',starts[7],starts[8],'The divider returns to the centre.'),
                ('Check',starts[8],starts[9],'Confirm the original direction.'),
                ('Restored',starts[9],min(starts[9]+45,starts[10]),'Two lanes each way.')])
        windows.append(('Round result',starts[10],min(starts[10]+114,len(items)),
                  f'200 trips per road. Time saved was {saving:+.1%}, including entry delay.'))
        ensure(starts[5]<=centre-45 and centre+45<=starts[6] and times[centre-1]<3072<=times[centre],'peak overrun')
        last=0
        for label,a,b,caption in windows:
            ensure(last<=a<b and b<=len(items),'overlapping samples')
            last=b
            edit.append(dict(peak=peak,label=label,source=record['session'],begin=a,stop=b,
                full=origin+a,start=position,end=position+b-a,caption=caption,first_tick=times[a],last_tick=times[b-1]))
            position+=b-a
        origin+=len(items)
    ensure(origin==info['decoded'] and len(edit)==18 and position<origin,'invalid edit')
    return dict(edit=edit,frames=position,source=info['clip_sha256'],metadata=fingerprint(source),
                fps=FPS,script=fingerprint(Path(__file__)))


def timecode(n):
    s=round(n*1000/FPS)
    return f'{s//3600000:02d}:{s//60000%60:02d}:{s//1000%60:02d},{s%1000:03d}'


def labels(record,area):
    chapters=[';FFMETADATA1','title=Tidal | Reversible lane highlights','artist=Tidal']
    subtitle=[]
    for c in record['edit']:
        a,b=c['start'],c['end']
        chapters.extend(['[CHAPTER]','TIMEBASE=1/30',f'START={a}',f'END={b}',f"title={c['peak']} / {c['label']}"])
        if b-a>=44:
            subtitle.extend([str(len(subtitle)//4+1),timecode(a)+' --> '+timecode(b-1),c['caption'],''])
    meta=area/'chapters.ffmeta'
    srt=area/'English.srt'
    for file,x in ((meta,chapters),(srt,subtitle)):
        file.write_text('\n'.join(x)+'\n',encoding='ascii',newline='\n')
    return meta,srt,subtitle[2::4]


def verify(ffmpeg,path,item,strings):
    report=subprocess.check_output(ffmpeg+['-i',str(path),'-map','0:v:0','-progress','pipe:1',
                           '-nostats','-f','null','-'],text=True)
    ensure(int(re.findall('^frame=(\\d+)',report,re.M)[-1])==item['frames'] and 'progress=end' in report,'decode')
    metadata=subprocess.check_output(ffmpeg+['-i',str(path),'-f','ffmetadata','pipe:1'],text=True)
    chapters=[dict(p.split('=',1) for p in c.strip().splitlines() if '=' in p) for c in metadata.split('[CHAPTER]')[1:]]
    for a,b in zip(item['edit'],chapters,strict=True):
        top,base=map(int,b['TIMEBASE'].split('/'))
        ensure(b['title']==a['peak']+' / '+a['label'],'wrong chapter')
        for at in ('start','end'):
            ensure(abs(a[at]-int(b[at.upper()])*top/base*FPS)<.05,'chapter boundary')
    exported=subprocess.check_output(ffmpeg+['-i',str(path),'-map','0:s:0','-f','srt','pipe:1'],text=True)
    ensure(all(x in exported for x in strings),'captions')


def generate(ffmpeg,rehearse):
    base=DATA if not rehearse else ROOT/'build/regional/show'
    journal=base/('cut1' if rehearse else 'movie')/'movie.json'
    area=DATA/'reel-rehearsal' if rehearse else AREA
    path=(area/MOVIE.name if rehearse else MOVIE)
    ensure(not path.exists(),'already encoded')
    area.mkdir(exist_ok=True,parents=True)
    full=PUB/('Tidal-Regional.mp4' if rehearse else 'Tidal-Vision.mp4')
    item=plan(base,journal)
    ensure(fingerprint(full)==item['source'],'different long version')
    common=[str(ffmpeg),'-nostdin','-v','error','-xerror','-hide_banner','-threads','3']
    m,s,cues=labels(item,area)
    edits=item['edit']
    partial=area/'edit.mp4'
    ensure(not partial.exists(),'inspect partial recording')
    if rehearse:
        # Exercise the cut on old compressed video. The final cut uses RGB.
        choices='+'.join(f"between(n,{v['full']},{v['full']+v['stop']-v['begin']-1})" for v in edits)
        source=['-i',str(full)]
        filt="select='"+choices+"',setpts=N/(30*TB)"
    else:
        source=['-f','rawvideo','-pixel_format','rgb24','-video_size','1600x900','-framerate','30','-i','pipe:0']
        filt='vflip'
    cmd=common+['-n',*source,'-f','ffmetadata','-i',str(m),'-i',str(s),'-map','0:v:0','-map','2:s:0',
        '-map_metadata','1','-map_chapters','1','-vf',filt,'-fps_mode:v','passthrough','-enc_time_base:v','1:30',
        '-an','-c:v','libx264','-threads','4','-preset','fast','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',
        '-c:s','mov_text','-metadata:s:s:0','language=eng','-disposition:s:0','0',str(partial)]
    flags=getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0)|getattr(subprocess,'CREATE_NO_WINDOW',0)
    proofs={}
    if rehearse:subprocess.run(cmd,check=True,creationflags=flags)
    else:
        meta=read(journal)
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,creationflags=flags) as child:
            frames=0
            for source in meta['sources']:
                name=source['session']
                raw=base/name/'frames.rgb'
                ensure(raw.stat().st_size==BLOCK*source['frames'],'uncompressed recording')
                h=sha256();chosen=sha256();subset=set()
                for clip in edits:
                    if clip['source']==name:subset.update(range(clip['begin'],clip['stop']))
                with raw.open('rb') as f:
                    for j in range(source['frames']):
                        data=f.read(BLOCK)
                        ensure(len(data)==BLOCK,'incomplete frame')
                        h.update(data)
                        if j in subset:
                            chosen.update(data)
                            child.stdin.write(data)
                            frames+=1
                ensure(h.hexdigest()==source['rgb_sha256'],'source movie changed')
                proofs[name]=dict(original=h.hexdigest(),included=chosen.hexdigest(),frames=len(subset))
            child.stdin.close()
            ensure(child.wait()==0 and frames==item['frames'],'video ingest')
    verify(common,partial,item,cues)
    item.update(movie=fingerprint(partial),source_rgb=proofs,rehearsal=rehearse,subtitles=len(cues))
    with (area/'reel.json').open('x',encoding='ascii',newline='\n') as f:
        json.dump(item,f,sort_keys=True,indent=2)
        f.write('\n')
    ensure(not path.exists(),'already present')
    partial.rename(path)
    print(path,item['frames'],'decoded',round(item['frames']/FPS,2),'seconds',item['movie'])


def check(local):
    original=DATA/'movie/movie.json'
    result=read(AREA/'reel.json')
    ensure(not result['rehearsal'],'rehearsal cannot be published')
    for key,value in plan(DATA,original).items():ensure(result[key]==value,'different edit or source')
    frames=0
    for record in read(original)['sources']:
        proof=result['source_rgb'][record['session']]
        ensure(proof['original']==record['rgb_sha256'] and len(proof['included'])==64,'source changed')
        frames+=proof['frames']
    ensure(frames==result['frames'] and result['subtitles']==sum(v['end']-v['start']>=44 for v in result['edit']),
           'included frames or captions')
    if local:
        ensure(result['movie']==fingerprint(MOVIE) and result['source']==fingerprint(PUB/'Tidal-Vision.mp4'),'paired video')
    print('Checked',len(result['edit']),'chapters and',frames,'source frames')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--encoder')
    p.add_argument('--rehearse',action='store_true')
    p.add_argument('--local',action='store_true')
    args=p.parse_args()
    if args.encoder:generate(args.encoder,args.rehearse)
    if not args.rehearse:check(args.local or args.encoder)
