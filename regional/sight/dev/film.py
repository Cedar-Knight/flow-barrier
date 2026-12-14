"""Verify the live display against sensor and game records, then encode the original RGB."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from verify import read,sha,check,rows,exposures,WORK,audit
from regional.show.verify import verify_film
from regional.show.dev.film import run as encode,FPS

LABELS=['Start','Matched roads','Drain the lane','Move the barrier','Check direction',
        'Open the lane','Close the loan','Return the barrier','Check restoration','Two lanes each way','Results']
FIELDS='simulation_frame split fixed_wait tidal_wait fixed_passed tidal_passed'.split()
CAM='lens_frame lens_t offset zoom pairs_f pairs_b vote_ok vote_f vote_b'.split()


def verify_display(folder,run,table):
    """Read camera preview packets by ID and the last actual policy sample by time."""
    packets=exposures(folder)
    check(set(packets)=={(1,0)},'one camera only')
    clock=packets[1,0]
    by_id={int(v['frame']):v for v in clock.values()}
    lookup={}
    for choice,stamp in zip(run['decisions'],run['votes'],strict=True):
        check(choice['frame']==stamp['t'],'voting clock')
        feed=clock.get(stamp['w_at'])
        check(bool(feed)==bool(stamp['w_at']),'vote readback')
        counts=[int(feed['pairs_'+k]) if feed else 0 for k in 'fb']
        lookup[choice['frame']]=[choice['usable'],*counts,choice['target'],stamp['w_streak']]
    last=-1
    data=[];focus=[];first=set()
    for i,row in enumerate(table):
        t=int(row['simulation_frame'])
        values=[int(row[k]) for k in FIELDS]
        values.append(round(float(row['progress'])*10000))
        if row['site']!='':
            idx=int(row['lens_frame'])
            check(row['site']=='0' and last<=idx and idx in by_id,'unknown lens frame')
            r=by_id[idx]
            check(row['lens_t']==r['t'] and row['offset']==r['offset'],'incorrect pose in panel')
            check(all(row[k]==r[k] for k in ('pairs_f','pairs_b')),'camera counter mismatch')
            vote=lookup[t-t%128]
            check([int(row[k]) for k in CAM[-3:]]==vote[:3],f'display and decision diverged at {i}')
            last=idx;first.add(idx)
            if int(row['zoom']):
                check(row['step']=='Open','zoom covers an activation')
                focus.append(i)
            values.extend([idx,round(float(r['t']),3),round(float(r['offset']),3),int(row['zoom']),
                           int(r['pairs_f']),int(r['pairs_b']),*vote])
        else:
            check(not any(row[k] for k in CAM),'incomplete preview')
        data.append(values)
    check(len(focus)>20 and len(first)>100,'unrecorded live image')
    return dict(series=data,firstZoom=focus[0],zoomFrames=len(focus),images=len(first))


def analyze(session,morning,base,check_physical=True):
    if check_physical:audit(session,WORK/'Trace.exe')
    sub,=session.glob('run-*')
    r=read(sub)
    cfg,=r['setup']
    peak='AM' if morning else 'PM'
    direction='inbound' if morning else 'outbound'
    check(cfg['profile']==('Morning' if morning else 'Evening') and cfg['policy']=='Vision1'
          and cfg['mechanism']=='Spine','wrong camera profile')
    count,phases=verify_film(session/'frames.csv',[r])
    live=verify_display(session,r,rows(session/'frames.csv'))
    check(len(live['series'])==count,'incomplete chart')
    log=(session/'session.log').read_text(encoding='utf-8-sig')
    record,=re.findall(r'RECORD (\d+x\d+) frames=(\d+) unique=(\d+) fps=(\d+)',log)
    size=record[0]
    check(list(map(int,record[1:]))==[count,count,FPS],'dropped capture')
    raw=session/'frames.rgb'
    w,h=map(int,size.split('x'))
    if check_physical:check(raw.stat().st_size==count*w*h*3,'unexpected RGB length')
    a,b=r['result']
    change1,change2=r['changes']
    check((change1['new'],change2['new'])==((3 if morning else 1),2),'wrong direction')
    gain=1-b['total_frames']/a['total_frames']
    words=['A camera looks along the divider. It watches both directions.',
           'The upper road stays at two lanes each way. The lower road can adapt.',
           'Close one lane. Check both physical occupancy and assigned paths.',
           'The powered ends pull a chain of 68 sections across the lane.',
           'The same three road segments reverse. The entrance stays closed.',
           f'Three lanes now run {direction}. Compare the two entry queues.',
           'The loan ends. Stop admitting vehicles to this lane.',
           'The wheel units bring the divider back to the centre.',
           'Check the original direction before reopening.',
           'Both directions have two lanes again.',
           f"{a['trips']} trips per road. Time saved per trip was {gain:+.1%}, including entry delay."]
    check(len(phases)==len(words),'incomplete transfer')
    chapters=[]
    for j,(phase,offset,tick) in enumerate(phases):
        end=phases[j+1][1] if j+1<len(phases) else count
        check(end>offset,'unrecorded phase')
        chapters.append(dict(title=f'{peak} / '+LABELS[j],session=session.name,phase=phase,start=base+offset,
                             end=base+end,sim_frame=tick,line=words[j]))
    live.update(fromFrame=base,toFrame=base+count,changes=r['changes'],result=r['result'],source=session.name,
                chapters=[c['start'] for c in chapters],peak=peak)
    return (raw,size,count,chapters),live


def page(args):
    info=json.loads((args.work/'movie.json').read_text(encoding='ascii'))
    check(sha(args.out)==info['clip_sha256'],'video hash')
    scenes=[];start=0
    for i,session in enumerate([args.am,args.pm]):
        source=info['sources'][i]
        check(source['session']==session.name and sha(session/'frames.csv')==source['table_sha256'],'wrong scene table')
        (_,size,count,chapters),scene=analyze(session,i==0,start,False)
        check(chapters==info['chapters'][i*11:(i+1)*11] and size==info['size'] and source['frames']==count,'chapter drift')
        start+=count;scenes.append(scene)
    check(start==info['decoded'] and info['fps']==FPS,'timeline drift')
    data=dict(scenes=scenes,fps=FPS,frames=start,sha256=info['clip_sha256'])
    template=(HERE/'player.html').read_text(encoding='utf8')
    check(template.count('__RECORD__')==1 and args.out.name=='Tidal-Vision.mp4','viewer configuration')
    payload=json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    target=args.out.with_suffix('.html')
    target.write_text(template.replace('__RECORD__',payload),encoding='utf8',newline='\n')
    summary={'video':info['clip_sha256'],'player':sha(target),'frames':start,'scenes':[]}
    for scene in scenes:
        summary['scenes'].append({k:v for k,v in scene.items() if k!='series'})
    (args.work/'player.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='ascii',newline='\n')
    print(target.name,'verified',[(s['images'],s['zoomFrames']) for s in scenes],summary['player'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('am','pm','work','out'):p.add_argument(key,type=Path)
    p.add_argument('--encoder',default='ffmpeg')
    p.add_argument('--viewer-only',action='store_true')
    a=p.parse_args()
    if not a.viewer_only:
        def part(path,am,start):return analyze(path,am,start)[0]
        encode(a,part,title='Tidal Sight | One camera, two directions')
    page(a)
