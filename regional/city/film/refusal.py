"""Short, explicitly separate example of restoring the original direction without movement."""
import json
import os
import subprocess
import sys
from bisect import bisect_left
from highlight import check,confirm,write_csv,FFMPEG,ROOT,RUNS,EVID,to_json,rows,digest


def read(file):return json.loads(file.read_bytes())


def export(name):
    check(name.isalnum(),'Invalid trial ID')
    raw=RUNS/name
    dest=EVID/'film'/name
    trial=EVID/'street'/name
    meta=read(dest/'cancelled.json')
    log=read(trial/'cancelled_rail.json')
    access=read(trial/'terminal_matches.json')
    data=read(trial/'account.json')
    clip=raw/'street.mp4'
    check(not meta['admitted'] and not log['movement_ticks'] and not data['opened'] and
          meta['digest']==digest(clip) and meta['frame_ledger']==digest(raw/'live.csv') and
          meta['clock']==digest(dest/'clock.json') and read(dest/'clock.json')['passed'],'Refusal verification')
    holder=access['summary']['farthest']
    check(holder and holder['distance_m']>250 and holder['tick']<log['cancelled']-600,'No distinct hold')
    timeline=list(rows(raw/'live.csv'))
    stamps=[float(r['time']) for r in timeline]
    fps=int(meta['fps'])
    check(len(timeline)==meta['frames'] and fps==20,'Unexpected recording')
    events=[(data['request'],2,2,'ASK'),(data['withdrawn'],1,3,'WITHDRAW'),
            (holder['tick'],1,3,'CURB'),(log['body']['closest_tick'],2,2,'BODY'),
            (log['cancelled'],3,5,'CANCEL_SAME_DIRECTION')]
    source=[]
    units=[]
    for t,a,b,label in events:
        i=bisect_left(stamps,t)
        if label=='CURB':
            check(timeline[i]['state']=='1' and int(timeline[i]['unresolved'])>0 and
                  int(timeline[i]['read_at'])==t,'No visible veto at selected tick')
        elif label=='BODY':
            check(log['body']['contacts'] and timeline[i]['state']=='1' and
                  float(timeline[i]['pose'])==0,'Missing stationary incident')
        elif label=='WITHDRAW':
            check(timeline[i]['state']=='1','Missing withdrawal')
        else:check(timeline[i]['action']==label,'Mismatched chapter')
        start,end=i-fps*a,i+fps*b
        check(0<=start<i<end<len(stamps) and (not source or start>source[-1]),'Overlapping excerpts')
        units.append(dict(event=label,tick=t,source_begin=start,source_end=end,frame=len(source)+fps*a))
        source.extend(range(start,end))
    output=ROOT/'output/Tidal-City-Refusal.mp4'
    temp=output.with_suffix('.checking.mp4')
    check(not temp.exists(),'Existing intermediate')
    expr='+'.join(f"between(n,{v['source_begin']},{v['source_end']-1})" for v in units)
    args=[str(FFMPEG),'-n','-v','error','-i',str(clip),'-vf',f"select='{expr}',settb=expr=1/{fps},setpts=N",
          '-an','-frames:v',str(len(source)),'-fps_mode','cfr','-r',str(fps),'-c:v','libx264','-threads','4',
          '-pix_fmt','yuv420p','-crf','16','-movflags','+faststart',str(temp)]
    try:
        subprocess.run(args,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        worst,mean=confirm(clip,temp,fps,source)
        index=dest/'refusal_frames.csv'
        write_csv(index,'frame source tick state displayed',
                  ([k,i,timeline[i]['time'],timeline[i]['state'],timeline[i]['displayed']] for k,i in enumerate(source)))
        result=dict(run=name,decoded=len(source),seconds=len(source)/fps,chapters=units,
                    sha256=digest(temp),original=meta['digest'],frames=digest(index),mean=round(mean,4),max_error=round(worst,4))
        to_json(dest/'refusal.json',result)
        os.replace(temp,output)
        print(result)
    finally:
        if temp.exists():temp.unlink()


if __name__=='__main__':export(sys.argv[1])
