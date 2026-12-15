"""Cut chronological, normal-speed excerpts from the verified native recording."""
from pathlib import Path
import argparse
from bisect import bisect_left
import json
import os
import subprocess
import cv2
if __package__:
    from .review import RUNS,EVID,check,rows,write_csv,to_json,digest
else:
    from review import RUNS,EVID,check,rows,write_csv,to_json,digest
ROOT=EVID.parents[2]
FFMPEG=ROOT/'build/demo/encoder/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe'

def merge(windows,fps,size):
    parts=[]
    for a,b,key in sorted(windows):
        a=max(0,a);b=min(size,b)
        check(a<b,'Invalid film interval')
        if parts and a<=parts[-1][1]+fps:
            parts[-1][1]=max(parts[-1][1],b)
            parts[-1][2]+=' '+key
        else:parts.append([a,b,key])
    return parts

def plan(folder,metadata,gallery,script,timeline):
    fps=metadata['fps']
    index=[float(r['time']) for r in timeline]
    check(len(index)==metadata['frames'],'Movie metadata mismatch')
    def at(tick):
        k=bisect_left(index,tick)
        check(k<len(index),'Missing action frame')
        return k
    actions=list(rows(folder/'actions.csv'))
    def first(name,returning=None):
        return at(next(int(q['tick']) for q in actions if q['action']==name and
                  (returning is None or returning==(int(q['tick'])>script['opened']))))
    opening=first('OPEN')
    call=first('ASK_RETURN')
    closing=first('RETURN_WITHDRAW')
    restored=first('RESTORED')
    # Fixed selection rule. Use the first independently linked borrower.
    natural=min((v for v in gallery if v['phase']=='borrowed'),key=lambda v:(int(v['first_frame']),int(v['identity'])))
    begin=int(natural['first_frame']);end=int(natural['end_before'])
    check(opening<=begin<end<=closing,'Witness outside loan')
    spans=[(first('ASK')-3*fps,first('ASK')+2*fps,'request'),
        (first('DROP')-fps,first('DROP')+3*fps,'withdrawal'),
        (first('INVERT_CLOSED',False)-2*fps,opening+2*fps,'opening'),
        (begin-fps,end+2*fps,'native_passage'),(call-fps,call+2*fps,'return_request'),
        (closing-fps,closing+fps*2,'return_closure'),
        (first('INVERT_CLOSED',True)-2*fps,restored+4*fps,'restoration')]
    if any(r['action']=='PROTECTED_HOLD' for r in actions):
        hold=first('PROTECTED_HOLD');spans.append((hold-fps,hold+2*fps,'veto'))
    if 'rail' in metadata:
        spans.append((0,3*fps,'divider'))
        pieces=[]
        for r in timeline:
            if r['stroke']!='MOVE':continue
            i=int(r['frame'])
            if not pieces or i>pieces[-1][1]+1:pieces.append([i,i])
            else:pieces[-1][1]=i
        for start,end in pieces:
            spans.append((start-2*fps,end+2*fps,'return_rail' if int(timeline[start]['returning']) else 'deploy_rail'))
    return merge(spans,fps,len(index)),natural

def confirm(raw,cut,fps,source):
    a=cv2.VideoCapture(str(raw));b=cv2.VideoCapture(str(cut))
    check(all(v.isOpened() and abs(v.get(cv2.CAP_PROP_FPS)-fps)<.005 for v in (a,b)),'Frame rate')
    cursor=-1;errors=[]
    try:
        for i in source:
            check(i>cursor,'Repeated or reordered frame')
            while cursor<i-1:
                check(a.grab(),'Unexpected end of original')
                cursor+=1
            ok,x=a.read();cursor+=1
            done,y=b.read()
            check(ok and done and x.shape==y.shape==(900,1600,3),'Missing or altered frame size')
            check(abs(b.get(cv2.CAP_PROP_POS_MSEC)-len(errors)*1000/fps)<.2,'Nonuniform output clock')
            error=cv2.norm(x,y,cv2.NORM_L1)/x.size
            check(error<6,'Selected frame correspondence')
            errors.append(error)
        check(not b.read()[0],'Extra frames')
    finally:a.release();b.release()
    return max(errors),sum(errors)/len(errors)

def export(name,output):
    check(name.isalnum(),'Run name')
    folder=RUNS/name
    out=EVID/'film'/name
    movie=folder/'street.mp4'
    meta=json.loads((out/'film.json').read_text())
    check(meta['name']==name and meta['digest']==digest(movie) and
          meta['frame_ledger']==digest(folder/'live.csv'),'Source changed')
    proof=json.loads((EVID/'street'/name/'verification.json').read_text())
    audit=json.loads((EVID/'street'/name/'audit.json').read_text())
    check(proof['mechanism_verified'] and audit['files']['actions.csv']==digest(folder/'actions.csv'),'Unverified street')
    if 'rail' in proof:
        check(meta['rail']['clock']==digest(out/'clock.json') and
              json.loads((out/'clock.json').read_text())['passed'],'Presentation clock check')
        check('rail' in meta and proof['rail']['verified'] and meta['rail']['ledger']==digest(folder/'rail.csv')==
              proof['rail']['files']['rail.csv'] and meta['rail']['projections']==digest(folder/'tabs.csv'),
              'Unverified divider film')
    timeline=list(rows(folder/'live.csv'))
    windows,example=plan(folder,meta,list(rows(out/'vehicles.csv')),proof['guard'],timeline)
    fps=meta['fps']
    starts=[];source=[]
    for low,high,title in windows:
        starts.append([len(source),len(source)+high-low,low,high,timeline[low]['time'],timeline[high-1]['time'],title])
        source.extend(range(low,high))
    expr='+'.join(f'between(n,{a},{b-1})' for a,b,_ in windows)
    temp=output.with_suffix('.checking.mp4')
    check(not temp.exists(),'Outstanding film intermediate')
    output.parent.mkdir(parents=True,exist_ok=True)
    args=[str(FFMPEG),'-n','-v','error','-i',str(movie),'-vf',f"select='{expr}',settb=expr=1/{fps},setpts=N",
        '-an','-frames:v',str(len(source)),'-fps_mode','cfr','-r',str(fps),'-c:v','libx264','-threads','4','-pix_fmt','yuv420p','-crf','16','-movflags','+faststart',str(temp)]
    try:
        subprocess.run(args,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        worst,mean=confirm(movie,temp,fps,source)
        write_csv(out/'cuts.csv','start end_exclusive source_start source_end_exclusive first_tick last_tick contents',starts)
        write_csv(out/'frame_map.csv','frame source_frame tick state displayed',
            ([i,j,timeline[j]['time'],timeline[j]['state'],timeline[j]['displayed']] for i,j in enumerate(source)))
        results=dict(run=name,source_sha256=meta['digest'],video_sha256=digest(temp),fps=fps,decoded=len(source),
              seconds=round(len(source)/fps,3),mean_abs_error=round(mean,5),max_frame_mean_error=round(worst,5),
              linked_example=example,first_passage_second=round(source.index(int(example['first_frame']))/fps,3),
              rule='Chronological selections at source rate. First linked borrower. No synthetic frames or audio.')
        to_json(out/'highlight.json',results)
        os.replace(temp,output)
        print(results)
    finally:
        if temp.exists():temp.unlink()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('name')
    p.add_argument('--out',type=Path,default=ROOT/'output/Tidal-City-Street.mp4')
    args=p.parse_args()
    export(args.name,args.out)
