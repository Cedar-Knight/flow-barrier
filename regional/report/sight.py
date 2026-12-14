"""The live Tidal Sight trial and independent camera tests, in plain English.

Generate the published brief after replicate.py, paired.py and acceptance.py.
All traffic comparisons and estimator errors come from measured records.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from itertools import accumulate
from math import ceil
from pathlib import Path
import sys
from note import (Sheet, game_images, SPAN, REGIONAL, ROOT, L, R, H, A4, TEAL, BLUE, INK,
                  PALE, WHITE, SUB, LIGHT, RUST, LINE, HexColor, SOURCES, canvas, rows,
                  one, decimal, PdfReader)

HERE=REGIONAL/'sight'
HEAD=HERE/'evidence'
CITY=REGIONAL/'vision/evidence'
RAW=ROOT/'build/regional/sight'
WORK=ROOT/'build/regional/page-check'
TARGET=ROOT/'output/pdf/Tidal-Vision-Results.pdf'
STILLS=HERE/'figures'
BRIDGE=REGIONAL/'bridge'
SIXTH=REGIONAL/'confirm'
W=(SPAN-11)/2
Z=W*9/16
ARMS=('fixed','tidal')
TITLES={'centre':'1   Centre','random':'1   Drawn site','ends':'2   Ends','array':'5   Array','loops':'5   Counters'}
SOURCES.update({
    'Points':'https://arxiv.org/abs/1904.07850',
    'Tracking':'https://arxiv.org/abs/2110.06864',
    'Nano':'https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0',
    'ORT':'https://onnxruntime.ai/',
    'OV':'https://github.com/openvinotoolkit/openvino',
})


def read(f):
    return json.loads(f.read_text(encoding='utf-8-sig'))


def digest(f):
    h=hashlib.sha256()
    with f.open('rb') as b:
        for block in iter(lambda:b.read(1048576),b''):h.update(block)
    return h.hexdigest()


def verify(value,note):
    if not value:raise ValueError(note)


def pct(x,prec=1):
    return f'{float(x)*100:.{prec}f}%'


def sgn(n,prec=1):
    return f'{float(n):+.{prec}f}'


def change(ratio):
    return sgn(100*(ratio-1),2)+'%'


def spread(pair,digits=1):
    return ' to '.join(pct(v,digits) for v in pair)


def plotrange(values):
    return f'{min(values):,}–{max(values):,}'


def holding(study):
    # A request leaves this queue on admission. Vehicle creation can follow later.
    # Use counts at each integer simulation frame, with no moving average.
    end=5376
    delta=[[0]*(end+1) for _ in ARMS]
    jobs=[(j,i,c) for j in read(HERE/'matrix.json')['jobs'] if j['index']<=study.n
          for i,c in enumerate(j['cases'],1) if c['method']=='centre' and c['profile']!='Balanced']
    verify(len(jobs)==2*study.n,'queues from different experiments')
    for job,i,spec in jobs:
        path=RAW/job['name']
        log=read(path/'verified.json')[job['name']]['rounds'][i-1]
        fn=path/f"run-{i:02d}-{spec['profile']}"/'trips.csv'
        verify(digest(fn)==log['files']['trips'],'trip record changed')
        for r in rows(fn):
            a,b=int(r['request']),int(r['admit'])
            verify(0<=a<=b<=end,'waiting outside chart')
            d=delta[ARMS.index(r['policy'])]
            d[a]+=1
            d[b]-=1
    lines=[]
    for d,ref in zip(delta,study.a['directions'],strict=True):
        total=list(accumulate(d))
        verify(total[-1]==0 and min(total)>=0 and sum(total)==ref['queue_time'],'total waiting')
        lines.append([n/len(jobs) for n in total])
    return lines


class Study:
    def __init__(self,draft):
        self.preview=draft is not None
        if self.preview:
            preview=read(WORK/f'draft-{draft}.json')
            verify(preview['preview'] and preview['blocks']==draft and 1<=draft<=5,'draft')
            self.n=draft
            self.m=preview['methods']
            self.t=preview['accounting']
            self.timing=preview['latency']
            self.replay=read(WORK/'proof.json') if (WORK/'proof.json').exists() else None
            self.qa=None
            sys.path.insert(0,str(HERE))
            from fixed_check import analyze
            self.variation=analyze(draft)
            from mast import collect
            self.mast=collect(draft)['summary']
        else:
            self.n=5
            e=read(HEAD/'results.json')
            v=read(HEAD/'accounting.json')
            self.replay=read(HEAD/'replay.json')
            self.qa=read(HEAD/'acceptance.json')
            self.variation=read(HEAD/'fixed_check.json')
            self.mast=read(HEAD/'mast.json')['summary']
            verify(self.variation['matrix']==e['matrix'],'different fixed controls')
            verify(v['source']==digest(HEAD/'results.json'),'accounting hash')
            verify(e['matrix']==self.replay['matrix']==digest(HERE/'matrix.json'),'design mismatch')
            for p,sha in e['files'].items():verify(digest(HEAD/p)==sha,p)
            self.m=e['methods']
            self.t=v['tables']
            self.timing=e['latency']
        self.speed=read(CITY/'timing/speed.json') if (CITY/'timing/speed.json').exists() else None
        rate=HERE/'field_rate/outcome.json'
        self.rate=read(rate)['groups']['pooled']
        for f,h in read(rate)['inputs'].items():verify(digest(ROOT/f)==h,'sampling proof '+f)
        first=self.rate['all']
        verify(first['true']==4932 and first['eligible']==19203 and first['wanted']==17,'frame budget')
        inventory=RAW/f'stock-preview/{draft}' if self.preview else HERE/'inventory'
        self.stock=None
        if (inventory/'check.json').is_file():
            scope=read(inventory/'check.json')
            for f,h in scope['inputs'].items():
                path=(inventory if f.endswith('.csv') else HERE)/f
                verify(digest(path)==h,'stock proof '+f)
            verify(scope['polls']==self.n*246,'number of polls')
            self.stock=scope['methods']
        if not self.preview:verify(self.stock,'missing inventory tests')
        self.all=self.m['All']['methods']
        self.peak=self.m['Peaks']['methods']
        self.check=self.m['Peaks']['comparison']
        self.c=self.peak['centre']
        self.a=self.t['Peaks']['centre']
        self.balanced=self.m['Balanced']['methods']
        self.records=rows(CITY/'performance.csv')
        self.city=read(CITY/'corpus.json')
        self.audit=read(CITY/'partitions.json')
        self.eye=read(CITY/'line_visibility.json')['key']
        self.site=rows(CITY/'watch-city.csv')
        self.city_replay=read(HERE/'shadow/check.json')
        self.direction=read(HERE/'shadow/alternatives.json')['prior_test']['slow']
        self.teams=len(TITLES)
        self.pairs=sum(m['pairs'] for m in self.all.values())
        self.trips=sum(m['completed'] for m in self.all.values())
        self.stills={}
        for group in ('field','city','night'):
            for info in read(STILLS/f'{group}.json'):
                fn=STILLS/info['still']
                verify(digest(fn)==info['sha'],'figure mismatch '+fn.name)
                self.stills[fn.stem]=info
        self.mount=None
        if (BRIDGE/'figures/panels.json').is_file() and (BRIDGE/'evidence/summary.json').is_file():
            self.mount=read(BRIDGE/'evidence/summary.json')
            self.plan=read(BRIDGE/'layout.json')
            verify(digest(BRIDGE/'layout.json')==self.mount['layout'],'mount study')
            for f,sha in self.mount['files'].items():verify(digest(BRIDGE/'evidence'/f)==sha,f)
            panels={q['key']:q for q in read(BRIDGE/'figures/panels.json')}
            for site in self.plan['pairs'][:2]:
                pair=[panels[site[k]] for k in ('high','low')]
                verify(pair[0]['clock']==pair[1]['clock'],'unsynchronized pictures')
                for row in pair:
                    f=BRIDGE/'figures'/row['still']
                    verify(row['frame']==256 and digest(f)==row['sha'],'paired exposure')
                    self.stills[f.stem]=row
        self.sixth=None
        if (SIXTH/'evidence/summary.json').is_file():
            self.sixth=read(SIXTH/'evidence/summary.json')
            self.new_views=read(SIXTH/'figures/frames.json')
            verify(self.sixth['images']==3072 and len(self.new_views)==2,'sixth map')
            verify(self.new_views[0]['clock']==self.new_views[1]['clock'],'different camera clocks')
            verify(self.sixth['polls']==digest(SIXTH/'evidence/polls.csv'),'polls')
            for rel,sha in self.sixth['files'].items():verify(digest(ROOT/rel)==sha,'paired data '+rel)
            for row in self.new_views:
                f=SIXTH/'figures'/row['still']
                verify(row['frame']==256 and digest(f)==row['sha'],'extra exposure')
                self.stills[f.stem]=row
        verify(self.pairs==15*self.n and self.trips==5480*self.n and self.a['n']==self.c['n'],'case count')
        self.queue=holding(self)
        if not self.preview:
            verify(self.speed and self.replay and self.qa,'supplementary audits')
            verify(self.check['resamples']==3125,'unexpected sensitivity analysis')

    def row(self,trial='units02-holdout',group='all',level='collection'):
        return one(self.records,trial=trial,group=group,level=level)

    def photo(self,p,key,x,y,*,gates=False,mark=None,zoom=1,cx=.5,cy=.5):
        record=self.stills[key]
        folder=BRIDGE/'figures' if key.startswith('paired-') else STILLS
        if key.startswith('sixth-'):folder=SIXTH/'figures'
        game_images(p,folder/record['still'],x,y,W,Z,cx,cy,zoom)
        if not gates:return
        verify((zoom,cx,cy)==(1,.5,.5),'marker projection after cropping')
        k=W/640
        pdf=p.pdf
        pdf.saveState()
        for g,num in zip(record['gates'],(20,30),strict=True):
            yy=y+g*k
            pdf.setDash([3.1,1.9])
            p.line(x+26,yy,x+W-3,yy,INK,1.85)
            p.line(x+26,yy,x+W-3,yy,'#FFDD73',.95)
            pdf.setDash([])
            p.rect(x,yy-5.2,24,10.4,INK)
            p.text(x+12,yy+2.35,str(num)+' m',6.9,'Med',WHITE,'center',22)
        if mark=='boxes':
            for x0,y0,x1,y1,score in record['boxes']:
                verify(score>=record['box_threshold'],'display score')
                for col,stroke in ((INK,1.5),('#70FFCF',.8)):
                    pdf.setStrokeColor(HexColor(col))
                    pdf.setLineWidth(stroke)
                    pdf.rect(x+x0*k,H-y-y1*k,(x1-x0)*k,(y1-y0)*k,stroke=1,fill=0)
        elif mark:
            u,v=record['anchor']
            for col,lw in ((INK,2.8),(mark,1.55)):
                pdf.setStrokeColor(HexColor(col))
                pdf.setLineWidth(lw)
                pdf.circle(x+u*k,H-y-v*k,6,fill=0,stroke=1)
        pdf.restoreState()


def captions(p,y,a,b):
    for x,txt in zip((L,R-W),(a,b)):
        p.text(x,y,txt,9.4,'Med',SUB,limit=W)


def series(p,y,h,lines):
    x=L+23
    w=R-x-13
    ceiling=10*ceil(max(map(max,lines))/10)
    dx=w/5376
    p.rect(x+512*dx,y,(3072-512)*dx,h,LIGHT)
    for n in range(0,ceiling+1,10):
        top=y+h*(1-n/ceiling)
        p.line(x,top,x+w,top,LINE,.52)
        p.text(x-8,top+3,n,8.8,'Mono',SUB,'right')
    for t in (0,512,1536,2304,3072,3840,4608,5376):
        p.text(x+t*dx,y+h+15,f'{t:,}',8.4,'Mono',SUB,'center')
    for seq,c in zip(lines,(BLUE,TEAL),strict=True):
        curve=[]
        old=None
        for t,a in enumerate(seq):
            if a==old:continue
            if t:curve.append((x+t*dx,y+h*(1-old/ceiling)))
            old=a
            curve.append((x+t*dx,y+h*(1-a/ceiling)))
        curve.append((x+w,y+h))
        p.chartline(curve,c,1.35)


def front(pdf,i,s):
    p=Sheet(pdf,i,'Cities: Skylines    /    Tidal Sight 3.0','One camera, two directions')
    b=s.c
    p.paragraph(125,f"With one camera on the divider, lane reversal cut mean trip time by {pct(b['saving'],2)} across {b['pairs']} peak trials. "
        f"Vehicles spent {b['entry_change']:.1f} fewer frames waiting to enter. Driving time fell by just {b['travel_change']:.2f} frames.",size=11.5,leading=16.6,lines=3)
    s.photo(p,'field',L,176,gates=True,mark='boxes')
    s.photo(p,'spine',R-W,176,cx=.64,cy=.53,zoom=1.86)
    captions(p,333,'Camera view  /  detections and counting lines','Player view  /  the divider in motion')
    p.paragraph(356,"Two isolated roads received the same generated requests. The game drove the cars. One road kept two lanes each way. The other could lend a third lane to the busier side. Trip time runs from request to the 150 m finish line, including closures.",size=10.9,leading=15,lines=3)
    table=[]
    for label,key in [('Morning','Morning'),('Evening','Evening'),('Both peaks','Peaks'),('Balanced','Balanced')]:
        a=s.m[key]['methods']['centre']
        table.append([label,f"{a['n']:,}",decimal(a['fixed']),decimal(a['active']),pct(a['saving'],2),
                      f"{a['peak_before']:.1f} to {a['peak_after']:.1f}",f"{a['borrowed']:,}"])
    p.grid(402,['Demand','Trips / road','Fixed','Camera','Saving','Peak queue','New lane'],[90,74,63,62,66,92,SPAN-447],table,rh=22.8,hi=(4,),shade=2,sz=10.4)
    p.paragraph(535,"Times are mean simulation frames per trip. Peak queue averages the highest number waiting to enter each run. New lane counts trips using the reversed lane. Both roads used a 6 m entry gap.",size=9.5,leading=13,lines=2)
    p.title(577,'Waiting to enter')
    p.text(L+133,576,'Mean across both peaks',9.4,'Med',SUB)
    for x,c,label in ((R-151,BLUE,'Fixed 2+2'),(R-65,TEAL,'Camera')):
        p.line(x,573,x+15,573,c,1.8)
        p.text(x+21,576,label,9.4,'Med',c)
    series(p,595,95,s.queue)
    f,t=s.a['directions']
    p.paragraph(729,f"During the shaded peak, the two directions received 120 and 10 requests, reversed in the evening. By frame 3,072, {t['finished_at_peak']:,} cars had crossed the finish line on the camera road versus {f['finished_at_peak']:,} on the fixed road across {b['pairs']} peaks. Citywide effects remain unknown.",size=10.1,leading=13.3,lines=3)
    p.bottom('sight/evidence/estimates.csv    /    accounting.json    /    field01local    /    trips.csv')


def contrast(pdf,i,s):
    p=Sheet(pdf,i,'Camera budget    /    Paired trials','How much did one camera retain?')
    b=s.c
    low,high=b['retention_band']
    if s.preview:
        verdict='The full set of request seeds is still pending.'
    elif low<.90<high:
        verdict='The range crosses 90%, so this run cannot establish a reliable 90% return.'
    elif high<.90:
        verdict='Even the upper end of this range falls below the proposed 90%.'
    elif low>=.90:
        verdict='This clears the proposed 90% on this road. Wider use needs a new test.'
    else:
        verdict='The 90% proposal needs a new test.'
    p.paragraph(125,f"One camera retained {pct(b['retention'],1)} of the saving from complete counters at five sites. The 95% range was {spread(b['retention_band'])}. {verdict}",size=11.5,leading=16.3,lines=3)
    measures=[]
    for key,label in TITLES.items():
        q=s.peak[key]
        measures.append([label,pct(q['saving'],2),spread(q['band']),f"{q['timely']} / {q['pairs']}",
                         change(q['opposite_mean_ratio']),change(q['opposite_p95_max'])])
    p.grid(177,['Sites','Saving','95% range','On time','Other mean','Worst P95'],
           [104,66,111,64,86,SPAN-431],measures,shade=0,hi=(1,),rh=24,sz=10.8)
    p.paragraph(340,"Each setup had its own fixed road. On time means the extra lane opened in the requested direction before frame 3,072. The last two columns show time changes for the quieter direction. Worst P95 is the largest rise in the 95th percentile across peak trials.",size=10.1,leading=13.8,lines=3)
    p.title(398,'Does location change the result?')
    p.paragraph(420,"The centre minimized the distance to the farther end of a 72 m span. The draw used each of the five positions once. This single draw cannot rank sites. Adding cameras also changed voting rules and processing delay.",size=10.6,leading=14.1,lines=3)
    axis=range(1,s.n+1)
    head=['Peak saving']+[f'Seed {i}' for i in axis]
    body=[]
    for key in ('centre','random','loops'):
        body.append([TITLES[key]]+[pct(r,2) for r in s.peak[key]['seed_savings']])
    p.grid(464,head,[113]+[(SPAN-113)/s.n]*s.n,body,rh=21.5,shade=0,sz=10.5)
    diff=s.check
    left,right=diff['difference_band']
    repeated=[t for t in s.variation['trials'] if t['also_central'] and t['profile']=='Morning']
    why=f"Centre minus draw was {sgn(diff['centre_less_random']*100,2)} percentage points (95% range {sgn(left*100,2)} to {sgn(right*100,2)})."
    if repeated:
        dupe=repeated[0]['repeat']
        q=s.variation['peaks']['methods']['centre']
        verify(dupe['same_trigger'] and repeated[0]['block']==2,'repeated camera')
        why+=(f" In seed 2 both used the centre. The morning gap fell from {100*abs(dupe['paired_difference']):.2f} to {100*abs(dupe['common_difference']):.2f} points when we used the mean of all five fixed roads for that seed and peak. With this extra check across all peaks, one camera retained {pct(q['common_retention'])}.")
    p.paragraph(568,why,size=10.2,leading=13.3,lines=4)
    p.title(635,'Who waited longer?')
    a=s.a
    balanced=s.balanced['centre']['registered']
    extra=('No lane changed under balanced demand.' if not balanced else f'Balanced traffic triggered {balanced} loans.')
    p.paragraph(657,f"With one centre camera, {a['faster']:,} matched trips finished faster, {a['same']:,} tied and {a['slower']:,} took longer. In the quieter direction, P95 rose by over 10% in {b['p95_cost']} of {b['pairs']} peak trials. {extra}",size=10.45,leading=13.5,lines=3)
    p.rect(L,705,SPAN,57,LIGHT)
    p.paragraph(721,f"We pooled total trip time within each method. The ranges use all {diff['resamples']:,} ordered resamples of {s.n} request seeds, keeping directions and methods together. They describe sensitivity to the tested seeds. Thousands of trips do not give thousands of independent trials.",x=L+10,w=SPAN-20,size=9.9,leading=13.1,lines=3)
    p.bottom('sight/matrix.json    /    evidence/results.json    /    accounting.json    /    fixed_check.json')


def cities(pdf,i,s):
    p=Sheet(pdf,i,'Independent image test    /    Natural traffic','Can it count traffic in other cities?')
    a=s.row()
    split=s.audit['by_split']
    unit=s.city['fit']
    total=s.city['total']
    verify(total['frames']==s.audit['all_frames'] and not any(v['identical_rgb'] for v in s.audit['comparison']),'overlap')
    p.paragraph(124,f"In {int(a['frames']):,} images from Clean Up Crew and By The Dam, the selected model matched {a['matched']} of {a['true']} passages. Its precision was {pct(a['precision'])} and its recall was {pct(a['recall'])}. The game supplied the reference. No city traffic was redirected.",size=11.3,leading=16.1,lines=3)
    s.photo(p,'counted',L,174,gates=True,mark='#50FBD0')
    s.photo(p,'missed',R-W,174,gates=True,mark='#FF775F')
    captions(p,332,'Matched   /   Clean Up Crew, clip 01','Missed   /   By The Dam, clip 01')
    p.paragraph(354,"Circles mark the game’s crossing location. A match needs the same direction, a second crossing within 12 simulation frames and a lateral error of at most 2.25 m. Hidden vehicles still count.",size=10.2,leading=14.3,lines=2)
    body=[]
    for title,key in [('YOLOX-Nano','nano-holdout'),('First fit','lens01-holdout'),('Selected model','units02-holdout')]:
        r=s.row(key)
        body.append([title,r['matched'],r['false'],r['missed'],decimal(r['f1'],3),pct(r['volume_wape'])])
    p.grid(387,['CPU detector','Matched','Extra','Missed','F1','Count error'],[133,80,65,77,61,SPAN-416],body,rh=23,shade=2,hi=(4,),sz=10.6)
    p.paragraph(499,f"F1 combines precision and recall for all {a['true']} passages. Count error (WAPE) is the sum of absolute errors across {a['direction_windows']} complete direction windows divided by their {a['true_window_passages']} actual passages.",size=10.1,leading=13.8,lines=3)
    p.title(562,'Better counting can still give worse advice')
    vote=lambda r,k:round(float(r[k+'_agreement'])*int(r[k+'s']))
    first=s.row('lens01-holdout')
    p.paragraph(584,f"The selected model agreed with {vote(a,'decision')} of {a['decisions']} reference decisions and {vote(a,'action')} of {a['actions']} calls to change direction. It proposed {a['spurious_actions']} unnecessary changes and picked the wrong side {a['wrong_side']} times. The first fit agreed on {pct(first['decision_agreement'])} of all decisions, against {pct(a['decision_agreement'])} for the selected model.",size=10.65,leading=14.4,lines=3)
    p.title(649,'How the model was tested')
    p.paragraph(671,f"The game rendered {total['frames']:,} images and supplied {total['visible_boxes']:,} accepted boxes. We trained on {unit['train']:,} images from two cities after excluding {unit['omitted']:,} questionable frames. We used {split['dev']['frames']:,} images from a third city for selection, then froze the model before recording the two test cities. No sequence or identical frame crossed a split.",size=10.25,leading=14.0,lines=4)
    p.text(L,746,"Methods",9.5,'Med',SUB)
    x=L+55
    for label,source in [('Objects as Points','Points'),('ByteTrack','Tracking'),('YOLOX-Nano weights','Nano')]:
        x=p.link(x,746,label,source)+19
    p.bottom('vision/evidence/performance.csv    /    corpus.json    /    partitions.json    /    city.json')

def blind(pdf,i,s):
    p=Sheet(pdf,i,'Error analysis    /    Four night views','What went wrong at the far line?')
    a=s.row()
    failed=sum(s.eye[k]['events']-s.eye[k]['matched'] for k in ('dam03','dam05'))
    p.paragraph(125,f"Two cameras in By The Dam missed all {failed} passages, or {pct(failed/int(a['missed']))} of all misses. Two other night views matched 60 of 61. The views differed in scenery, weather and traffic, so we cannot isolate the effect of darkness.",size=11.2,leading=15.7,lines=3)
    for row,(title,base) in enumerate((('By The Dam','dam'),('Clean Up Crew','crew'))):
        y=172+row*178
        labels=[]
        for x,k in zip((L,R-W),(base+'03',base+'05')):
            q=s.eye[k]
            s.photo(p,'night-'+k,x,y,gates=True)
            labels.append(f"{title} {k[-2:]}   /   {q['matched']} of {q['events']} matched")
        captions(p,y+157,*labels)
    p.paragraph(535,"Each image shows frame 448 of a night clip. Dashed lines mark the two counting locations. They are projected onto the image even where scenery hides the road.",size=10.1,leading=13.3,lines=2)
    p.title(579,'Scenery blocked the second measurement')
    q=s.eye['dam05']
    p.paragraph(601,f"In By The Dam 03, no lead vehicle pixels were visible just before or after any crossing at 30 m. In clip 05, scenery blocked about {pct(q['far']['scene_loss'])} of the far-line pixels. For {q['both_supported']} of {q['events']} vehicles, a label survived at both lines. The model still missed every full passage.",size=10.55,leading=14.2,lines=3)
    p.rect(L,648,SPAN,102,LIGHT)
    p.text(L+11,668,'Would the road controller choose the same direction?',11.7,'Med',TEAL)
    q=s.city_replay['all']
    z=q['actual']
    b=s.city_replay['bridge']
    p.paragraph(687,f"In a separate replay we held the road at 2+2. Every 128 ticks we compared camera votes with the same rule given full local counts and occupancy. Of {q['active']} requests in {q['polls']} polls, images got {z['correct']} right, missed {z['missed']} and chose the other side {z['wrong']} times. They added {z['extra']} requests. All {b['active']} at the two blocked views were missed. Keeping the last direction of motion for slow cars in a later replay gave {s.direction['correct']} correct, {s.direction['wrong']} opposite and {s.direction['extra']} extra calls. This change needs new data. No city lanes moved.",x=L+11,w=SPAN-22,size=10.1,leading=13.4,lines=5)
    p.bottom('vision/evidence/line_visibility.json    /    sight/shadow/polls.csv    /    alternatives.csv')


def mechanism(pdf,i,s):
    p=Sheet(pdf,i,'Inside the game    /    Lane reversal','How the lane changed direction')
    p.paragraph(125,f"A camera 9 m above the divider looks along the road. The order and timing of two crossings give direction and speed. Each image carries the mast position. Using the exposure clock alone would shift it by up to {s.mast['max_clock_difference_m']:.2f} m.",size=11.2,leading=15.5,lines=3)
    s.photo(p,'drive',L,172,cx=.64,cy=.53,zoom=1.86)
    s.photo(p,'borrow',R-W,172,cx=.491,cy=.528,zoom=2.44)
    captions(p,329,'During the shift   /   moving end unit','After the shift   /   extra inbound lane')
    p.paragraph(353,"Every 128 frames, each site weighs counts and slow traffic. A request needs two fresh votes. One camera uses local pressure only. Two must agree. With five, four must agree and none may object. Both multi-camera setups also check space at the receiving end.",size=10.6,leading=14.6,lines=3)
    p.title(418,'The first morning transfer')
    example=rows(RAW/'field01local/run-01-Morning/changes.csv')[0]
    ticks=[int(example[k]) for k in ('closed','empty','inverted','opened')]
    verify(example['old']=='2' and example['new']=='3' and ticks[2]-ticks[1]==416 and ticks[3]-ticks[2]==128,'transfer')
    # Show exact timestamps and equal stage labels. Not a duration axis.
    for step,(label,t) in enumerate(zip(('Close entry','Confirm empty','Reverse road','Open 3+1'),ticks)):
        x=L+step*SPAN/4
        if step<3:
            p.arrow(x+8,444,x+SPAN/4-9,444,LINE,1.35,4.5)
        p.dot(x+6,444,4.3,TEAL if step==3 else BLUE)
        p.text(x,467,label,11,'Med',INK,limit=SPAN/4-6)
        p.text(x,483,f'Frame {t:,}',9.4,'Mono',SUB)
    p.paragraph(510,"The game checks vehicles and reserved paths separately from the camera. Two clear readings release the drive units at both ends. The 68 hinged sections move 5 m in 416 frames. The same three road segments reverse. A further 128 frames of checks precede reopening.",size=10.65,leading=14.6,lines=3)
    p.title(578,'What the records confirm')
    closed=sum(x['swaps'] for x in s.all.values())
    closures=[n for v in s.t['All'].values() for n in v['closure']]
    verify(len(closures)==closed,'number of closures')
    p.paragraph(600,f"Across {s.pairs} paired trials, {s.trips:,} trips finished. The mod completed {closed} changes including returns. Closures lasted {plotrange(closures)} frames. No new admissions entered a closed lane. All vehicles on the test road used the game’s passenger car AI. The barrier follows a prescribed motion without a force model.",size=10.7,leading=14.5,lines=4)
    p.rect(L,662,SPAN,89,PALE)
    p.text(L+11,682,'Camera estimates cannot certify an empty lane',11.8,'Med',TEAL)
    if s.qa:
        f=s.qa['fault'];c=s.qa['blackout']
        copy=(f"With {f['missing']} clearance readings withheld, the first shift waited for fresh confirmation. "
              f"With the camera feed disabled, the road stayed at 2+2 for {c['completed']} trips. These separate fault tests do not establish safety outside the simulator.")
    else:
        copy='Independent camera and clearance interruption tests are outside the main trial. This preview excludes their results.'
    p.paragraph(702,copy,x=L+11,w=SPAN-22,size=10.3,leading=13.8,lines=3)
    p.bottom('field01local/run-01-Morning    /    interlock.csv    /    motion.csv    /    evidence/mast.json')


def telemetry(pdf,i,s):
    p=Sheet(pdf,i,'Runtime    /    Reproducibility','From pixels to a decision')
    count=sum(v['valid'] for v in s.timing.values())
    verify(s.mast['frames']==count,'live images')
    p.paragraph(125,f"Camera control used local summaries from {count:,} images. Sites shared no vehicle IDs. We replayed game measurements at the same exposure times and lane states. This measures agreement only.",size=11.35,leading=16,lines=3)
    body=[]
    for k,label in list(TITLES.items())[:-1]:
        m=s.all[k]['optical'];q=s.timing[k]
        body.append([label,pct(m['wape']),decimal(m['stock_mae'],2),pct(m['agreement']),
                     f"{m['matched']} / {m['changes']}",decimal(q['transport'][1])])
    p.grid(174,['Cameras','Count error','Stock MAE','Agreement','Changes','P95 ms'],
           [107,87,84,86,81,SPAN-445],body,rh=22,shade=0,hi=(3,),sz=10.45)
    p.paragraph(307,"Count error uses rolling windows across all demand profiles. Stock MAE is the mean absolute error in vehicles present. Agreement includes holds. The Changes column shows matches on active calls. P95 measures a round trip to the worker in milliseconds.",size=10.2,leading=14.1,lines=3)
    p.title(374,'Did the original images give the same decisions?')
    r=s.replay
    if r:
        q=r['totals']
        copy=(f"The first seed retained {q['frames']:,} original images. Reprocessing reproduced all {r['values']:,} control values bit for bit, excluding timing. The replay matched {q['matched']:,} of {q['truth']:,} vehicle passages across {q['streams']} site streams, with {q['predicted']-q['matched']} extra counts. The same car can pass several cameras.")
    else:copy='The first seed retained original images for a separate reproduction check.'
    p.paragraph(396,copy,size=10.65,leading=14.6,lines=4)
    p.title(463,'Compute cost on this PC')
    if s.speed:
        timing=s.speed['variants']
        bench=[]
        for key,label in [('nano','YOLOX-Nano on CPU'),('cpu','Selected on CPU'),('npu','Selected on Intel NPU')]:
            m=timing[key]
            verify(m['frames']==720,'timing sample count')
            bench.append([label,decimal(m['detect']['p50'],2),decimal(m['aggregate']['p50'],2),
                         decimal(m['total']['p50'],2),decimal(m['total']['p95'],2)])
        p.grid(479,['Device','Detect','Track','Total P50','Total P95'],[176,77,76,92,SPAN-421],bench,rh=21,hi=(3,),shade=2,sz=10.55)
    else:
        p.paragraph(501,'The isolated benchmark is reserved for the end of the live runs. No timing estimates are shown here.')
    p.paragraph(588,"Times are milliseconds on the same 720 development images after warm-up, with the order rotated. Detect and track show medians. Total includes both operations and excludes game rendering. The NPU is the local neural processor.",size=10.25,leading=14.2,lines=3)
    p.title(652,'Scope of the result')
    p.paragraph(675,"The test road has a clear view and controlled releases. One camera cannot see downstream spillback beyond its view. The city recordings expose blind spots. Before changing another road, check both lines, test mixed traffic and measure the cost to the quieter side again.",size=10.65,leading=14.8,lines=3)
    p.text(L,743,'Runtime',9.6,'Med',SUB)
    x=p.link(L+50,743,'ONNX Runtime','ORT')
    p.link(x+15,743,'OpenVINO','OV')
    p.text(R,743,"Recheck the data in Tidal-Vision-Evidence.zip",9.4,'Med',SUB,'right')
    p.bottom('sight/evidence/results.json    /    replay.json    /    vision/evidence/timing/speed.json')


def mount_check(pdf,i,s):
    p=Sheet(pdf,i,'Follow-up    /    By The Dam','Can the same mast see both lines?')
    r=s.mount
    pair=r['bridge']['pairs']
    n=r['bridge']['high']['true']
    verify(n==sum(pair[k] for k in ('retained','recovered','lost','both_missed')),'passage identity')
    p.paragraph(125,f"The original views missed every one of {n} new passages under the two bridges. With the same model, a lower camera matched {pair['recovered']} and missed {pair['both_missed']}. We evaluated each view separately.",size=11.25,leading=15.8,lines=3)
    for row,site in enumerate(s.plan['pairs'][:2]):
        y=171+row*174
        sub=[]
        for x,arm in zip((L,R-W),('high','low')):
            q=r['sites'][site['id']][arm]
            s.photo(p,'paired-'+site[arm],x,y,gates=True)
            sub.append(f"{site['location'].upper()}   /   {q['height']:g} m   /   {q['pitch']:.1f}° down   /   {q['matched']} of {q['true']}")
        captions(p,y+157,*sub)
    p.paragraph(526,"Each pair shares a render frame and vehicle poses. Both views use the 20 m and 30 m lines. We changed height and tilt together, keeping the 25 m point on the same image row.",size=10.15,leading=13.4,lines=2)
    stats=[]
    def percent(x):return '–' if x is None else pct(x)
    def result(x):return '–' if x is None else decimal(x,3)
    for label,k in (('Both bridges','bridge'),('Other road','side')):
        for which,title in (('high','Original'),('low','Lower')):
            stat=(r['bridge'] if k=='bridge' else r['sites'][k])[which]
            stats.append([label,title,f"{stat['matched']} / {stat['true']}",stat['extra'],result(stat['f1']),
                          percent(stat['wape']),f"{stat['agreed']} / {stat['decisions']}"])
    p.grid(559,['Location','View','Matched','Extra','F1','Count error','Votes'],[103,72,76,58,53,86,SPAN-448],
           stats,sz=10.35,rh=20,hi=(2,))
    p.paragraph(687,f"Votes show agreement with the reference, including holds. At the bridges the lower view still suggested the wrong side {r['bridge']['low']['wrong']} times. On the other road it lost {r['sites']['side']['pairs']['lost']} matches. These {r['frames']//2:,} night pairs test visibility only. They do not change the original scores.",size=10.3,leading=13.7,lines=3)
    p.text(L,746,'Replay all three sites in Tidal-Mounts.html',9.7,'Med',TEAL)
    p.bottom('bridge/layout.json    /    evidence/events.csv    /    summary.json    /    figures/panels.json')


def sixth_map(pdf,i,s):
    p=Sheet(pdf,i,'New city    /    Tornado Country','Did the changes work elsewhere?')
    d=s.sixth
    a,b=(d['pooled'][k] for k in ('high','low'))
    h=a['metrics']
    low=b['metrics']
    change=d['paired']
    verify(h['true']==low['true'] and h['matched']+change['net']==low['matched'],'paired counts')
    p.paragraph(125,f"We selected three sites on a sixth map using an earlier traffic survey. The model and both checks were fixed before recording. We paired {d['images']//2:,} exposures and found {h['true']} distinct passages. Both cameras saw the same traffic at the same time.",size=11.1,leading=15.5,lines=3)
    for x,q in zip((L,R-W),s.new_views):
        s.photo(p,'sixth-'+q['key'],x,173,gates=True)
    captions(p,330,*[f"First site   /   {r['height']:g} m above the road   /   {r['pitch']:.1f}° down" for r in s.new_views])
    p.title(368,'Two placements for a single camera')
    entries=[]
    for name,stats in [('Original',h),('Lower',low)]:
        ratio=lambda x: '–' if x is None else pct(x)
        entries.append([name,stats['matched'],stats['missed'],stats['extra'],ratio(stats['recall']),ratio(stats['precision'])])
    p.grid(383,['View','Matched','Missed','Extra','Recall','Precision'],[94,86,84,72,81,SPAN-417],entries,
           rh=21,sz=10.7,hi=(1,))
    p.paragraph(466,f"Both placements detected the same {change['retained']} passages and missed the same {change['both_missed']}. The higher view recorded an extra passage. These nine events give little evidence about the best angle.",size=10.4,leading=14,lines=3)
    p.title(523,'When traffic stops')
    p.paragraph(545,"The trial rule remembers direction after a car moves 5 m and uses it for slow observations. We kept all line counts fixed. A separate local reference included hidden vehicles. Occupancy error is mean absolute error in vehicles per direction.",size=10.35,leading=13.7,lines=3)
    body=[]
    for label,series in [('9 m',a),('5.5 m',b)]:
        for model,variant in [('Original','base'),('Memory','slow')]:
            row=series['decisions'][variant]
            body.append([label,model,decimal(row['stock_mae'],3),(f"{row['correct']} / {row['active']}" if row['active'] else '–'),
                         row['wrong'],row['missed'],row['extra']])
    p.grid(588,['Height','Rule','Error','Correct','Opposite','Missed','Extra'],[63,87,69,81,83,69,SPAN-452],
            body,rh=19.6,sz=10.1,hi=(2,))
    r=a['decisions'];v=r['base']['active']
    after=(f"Only {v} poll"+('s asked' if v!=1 else ' asked')+" for a change. That is too little evidence to judge direction." if v<6
           else f"Of {v} active reference calls, repeated votes can describe the same traffic episode.")
    if not v:after='The reference made no active request, so this test cannot judge direction.'
    p.paragraph(709,f"Correct means matching the side on active calls out of {r['polls']} polls per view. {after} The production mod is unchanged. No city road was reversed.",size=10.25,leading=13.5,lines=3)
    p.bottom('confirm/protocol.md    /    positions.csv    /    evidence/summary.json    /    polls.csv')


def curb_check(pdf,i,s):
    p=Sheet(pdf,i,'Road width    /    Stationary traffic','Could parked cars look like a queue?')
    sets=[]
    for label,area in [('Tornado Country','confirm'),('Alpine Villages','curb')]:
        d=REGIONAL/'curb'
        record=read(d/'evidence'/(area+'.json'))
        shot=read(d/'figures'/(area+'.json'))
        verify(digest(d/'figures'/shot['still'])==shot['sha'] and shot['frame']==256,'width photo')
        verify(digest(d/'evidence'/(area+'-polls.csv'))==record['polls'],'width records')
        verify(shot['width']==6 and record['images']==3072,'curb calibration')
        sets.append((label,shot,record))
    p.paragraph(125,"The original view extended 8.75 m to either side. It included parked cars on two-lane streets. We used the same images and model, but restricted the count to the two moving lanes. Their measured width was 6 m in total.",size=11.15,leading=15.7,lines=3)
    captions_=[]
    for x,(city,pic,record) in zip((L,R-W),sets):
        y=181
        game_images(p,REGIONAL/'curb/figures'/pic['still'],x,y,W,Z,.5,.5,1)
        for path,col in [('base','#FFDC76'),('road','#61FFCF')]:
            for stroke,thickness in [(INK,2.2),(col,1.1)]:
                pdf.saveState()
                if path=='base':pdf.setDash([3.4,2.1])
                p.chartline([(x+a*W/640,y+b*Z/360) for a,b in pic[path]],stroke,thickness)
                pdf.restoreState()
        captions_.append(f"{city}   /   segment {pic['segment']}   /   9 m view")
    captions(p,333,*captions_)
    p.paragraph(356,"Dashed yellow shows the original area. Solid green follows the mapped lanes. Each picture is the middle frame of the view with the most parked vehicle observations in its city.",size=10.2,leading=13.9,lines=2)
    data=[]
    for city,_,record in sets:
        for key,m in (('high','9 m'),('low','5.5 m')):
            r=record['summary'][key]
            a,b=r['base'],r['road']
            data.append([city,m,r['polls'],r['active'],f"{a['extra']} to {b['extra']}",
                      f"{a['stock_mae']:.3f} to {b['stock_mae']:.3f}"])
    p.grid(394,['City','View','Polls','Calls','Extra calls','Occupancy MAE'],[125,54,53,51,90,SPAN-373],data,
           rh=21,sz=10.4,hi=(4,5))
    p.paragraph(526,"Calls are local reference requests. Extra calls are suggestions when the reference held 2+2. The last two columns compare the original and mapped areas, in that order. Occupancy error is in cars per direction. Repeated polls can describe the same event.",size=10.2,leading=13.9,lines=3)
    p.title(594,'An independent check on another map')
    second=sets[1][2]['summary']['high']
    a,b=second['base'],second['road']
    verify(a['pairs_mae']==b['pairs_mae'],'crossing change')
    p.paragraph(616,f"Tornado Country suggested the change. We fixed the test and selected three Alpine Villages streets before recording. At 9 m the mean absolute error in crossings stayed at {a['pairs_mae']:.3f} per direction per poll. The reference used the same area for both methods.",size=10.5,leading=14,lines=4)
    message=('No reference vote called for a change on either map. This checks false alarms only. We cannot tell how well the narrower view would detect a real peak.' if not any(r['active'] for _,_,record in sets for r in record['summary'].values())
             else f"The Alpine reference gave {second['active']} active calls at 9 m. The original view matched {a['correct']} and the mapped view matched {b['correct']}. The sample is too small to establish performance at a peak.")
    p.paragraph(689,message+" This replay left the game mod and its results unchanged.",size=10.5,leading=14.3,lines=3)
    p.text(L,751,'Inspect the camera image at each poll in Tidal-Mounts.html',9.6,'Med',TEAL)
    p.bottom('curb/protocol.md    /    layout.json    /    evidence/confirm.json    /    evidence/curb.json')


def economy(pdf,i,s):
    p=Sheet(pdf,i,'Supplement    /    Recorded traffic','How much information was enough?')
    a=s.stock['array']['all']
    b=s.stock['ends']['all']
    estimates=a['methods']
    volume=s.n*123
    p.paragraph(125,"We tested two ideas on the same recorded traffic. Can an entrance count estimate how many cars are on the road? Can the detector skip images? These follow-ups kept the actual lane choices fixed.",size=11.2,leading=15.6,lines=3)
    p.title(187,'Counting cars inside a 72 m section')
    p.paragraph(209,f"Each direction had its own inlet. With no side roads, the actual number inside was exactly entries minus exits. However, missed counts can accumulate. On the five-camera runs the measured difference was negative in {a.get('negative',0):,} of {a['samples']:,} direction samples. The game supplied a separate check at every shared exposure used.",size=10.6,leading=14.2,lines=4)
    p.text(L,284,'Mean absolute error in cars per direction',10.5,'Med',INK)
    p.text(R,284,'Same five-camera recordings',9.6,'Sans',SUB,'right')
    series=[('One inlet per direction','inlet'),('Centre density','centre'),('Two end densities','ends'),
            ('Five local densities','five'),('Corrected count difference','correct_ends'),('Count difference','signed')]
    largest=max(estimates[key]['mae'] for _,key in series)
    x=L+155
    w=R-x-36
    for j,(label,key) in enumerate(series):
        top=304+j*17.8
        p.text(L,top,label,9.7,'Sans',INK)
        v=estimates[key]['mae']
        p.rect(x,top-7.6,w,7.5,LIGHT)
        p.rect(x,top-7.6,w*v/largest,7.5,TEAL if j==0 else RUST if j==5 else BLUE)
        p.text(R,top,decimal(v,3),9.5,'Mono',INK,'right')
    p.paragraph(423,f"The inlet estimate counted arrivals in the past 90 ticks. It assumes a speed of 0.8 m per tick. It can fail if traffic stops. Local density uses a 26 m band. Correction moves 13% toward the end densities. We used {a['samples']//2} of {volume} checks. In separate two-camera runs, inlet error was {b['methods']['inlet']['mae']:.3f} cars.",size=10.25,leading=13.7,lines=4)
    p.title(503,'What did skipping images cost?')
    tab=[]
    for key,label in [('all','All frames'),('even','Even frames'),('odd','Odd frames'),('quiet','No candidates'),('idle','No active tracks')]:
        q=s.rate[key]
        tab.append([label,f"{q['retained']:,}",f"{q['matched']:,}",f"{q['usable']} / {q['open_polls']}",
                    f"{q['correct']} / {q['wanted']}",q['extra_calls']])
    p.grid(520,['Rule','Images','Matches','Usable','Changes','Extra'],[137,73,72,83,76,SPAN-441],tab,sz=10.1,rh=20,hi=(4,),shade=0)
    q=s.rate['all'];alt=s.rate['idle']
    p.paragraph(666,f"First seed only. We scored {q['true']:,} passages across sites. Usable counts open polls with enough data. Changes match the physical replay. Extra counts unmatched changes. Waiting for no candidates saved nothing. Skipping after two frames without active tracks saved {q['retained']-alt['retained']} calls but missed a return. We kept the full frame rate.",size=10.5,leading=14.2,lines=4)
    p.text(L,747,'These tests measure estimation and decision errors. They do not estimate new trip times.',9.5,'Med',TEAL)
    p.bottom('sight/inventory/check.json    /    stock_plan.md    /    field_rate/outcome.json    /    sampling.md')


def compose(study):
    pages=(front,contrast,cities,blind,mechanism,telemetry)
    if study.mount:pages+=(mount_check,)
    if study.sixth:pages+=(sixth_map,)
    if (REGIONAL/'curb/figures/curb.json').exists():pages+=(curb_check,)
    if study.stock:pages+=(economy,)
    target=WORK/f'sight-{study.n}.pdf' if study.preview else TARGET
    target.parent.mkdir(exist_ok=True,parents=True)
    temp=WORK/'sight-pending.pdf'
    WORK.mkdir(exist_ok=True,parents=True)
    pdf=canvas.Canvas(str(temp),pagesize=A4,pageCompression=1,invariant=1)
    pdf.setTitle('Tidal Sight 3.0 | One camera, two directions')
    pdf.setAuthor('Tidal')
    pdf.setSubject('Paired game trials with camera feedback and independent traffic counts')
    pdf.study_pages=len(pages)
    pdf.stamp=(f'DRAFT   /   {study.n} OF 5' if study.preview else '15 DEC 2026')
    for index,page in enumerate(pages,1):page(pdf,index,study)
    pdf.save()
    document=PdfReader(str(temp))
    verify(len(document.pages)==len(pages) and len(document.outline)==len(pages),'PDF structure')
    for i,page in enumerate(document.pages,1):
        words=page.extract_text()
        verify(len(words)>600 and not any(z in words for z in ('\ufffd','NaN','None','\x00','PLACEHOLDER')),'PDF text')
        if not study.preview:verify(not any(z in words.lower() for z in ('draft','preview','pending')),'draft text')
        print(i,len(words.split()),words.splitlines()[3])
    verify(len(document.pages[2].get('/Annots',[]))==3 and len(document.pages[5].get('/Annots',[]))==2,'method links')
    if target.exists() and not study.preview and digest(target)==digest(temp):
        print('Verified identical report',digest(target))
        return
    temp.replace(target)
    print(target.name,target.stat().st_size,digest(target))


if __name__=='__main__':
    opts=argparse.ArgumentParser(description=__doc__)
    opts.add_argument('--draft',type=int,choices=range(1,6))
    compose(Study(opts.parse_args().draft))
