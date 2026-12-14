"""One-page sensitivity check. All cells come from the archived tick ledger."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import json
from note import Sheet, SPAN, REGIONAL, ROOT, L, R, A4, TEAL, BLUE, INK, PALE, SUB, LIGHT, RUST, LINE, WHITE, canvas, rows, PdfReader

DATA=REGIONAL/'commission/evidence'
TARGET=ROOT/'output/pdf/Tidal-Camera-Check.pdf'
WORK=ROOT/'build/regional/page-check'
ORANGE='#A85222'
RED='#A33538'
GREY='#E9EFEE'
LEGEND={'right':('Right',TEAL,'+'),'miss':('Miss',ORANGE,'M'),
        'extra':('Extra',RED,'E'),'hold':('Hold',GREY,'·')}


def check(test,msg):
    if not test:raise ValueError(msg)


def classify(row,col):
    r,q=row['ref'],row[col]
    if q==r:return 'hold' if q=='2' else 'right'
    if q=='2':return 'miss'
    if r=='2':return 'extra'
    raise ValueError('Opposite request must be shown explicitly')


def data():
    meta=json.loads((DATA/'comparison.json').read_bytes())
    for name,h in meta['files'].items():
        check(sha256((REGIONAL/name).read_bytes()).hexdigest()==h,name)
    events=DATA/'polls.csv'
    check(sha256(events.read_bytes()).hexdigest()==meta['ledger'],'changed ledger')
    record=rows(events)
    check(len(record)==202 and all(r['usable']=='1' for r in record),'poll eligibility')
    panel={}
    for name,choice in meta['selection'].items():
        panel[name]={}
        for side in ('high','low','selected'):
            clips=[e for e in record if e['site']==name and
                   (e['selected']=='1' if side=='selected' else e['clip']==name+side.title())]
            check(len({r['clip'] for r in clips})==1 and [int(r['poll']) for r in clips]==list(range(128,128*len(clips)+1,128)),'sequence')
            panel[name][side]={}
            for method in ('orig','memory','mapped'):
                q=meta['results'][name][side][method]
                dots=[classify(r,method) for r in clips]
                c=Counter(dots)
                check((q['correct'],q['missed'],q['extra'],q['quiet'],q['wrong'])==
                      (c['right'],c['miss'],c['extra'],c['hold'],0),'stored calls')
                panel[name][side][method]=dots
    site=json.loads((REGIONAL/'bridge/evidence/siting/check.json').read_bytes())['bridge']['sites']
    check([sum(site[k]['low'][f] for k in ('spanA','spanB')) for f in ('true','matched')]==[76,47]
          and not any(site[k]['high']['matched'] for k in ('spanA','spanB')),'paired crossing totals')
    return meta,panel


def line(p,label,events,y):
    p.text(L,y,label,10,'Med',INK)
    for i,item in enumerate(events):
        _,color,symbol=LEGEND[item]
        x=L+108+i*22
        p.rect(x,y-11,19.2,14.5,color)
        p.text(x+9.6,y-.4,symbol,9.7,'Bold',SUB if item=='hold' else WHITE,'center')
    c=Counter(events)
    p.text(R,y,f"{c['right']} / {c['right']+c['miss']}" if c['right']+c['miss'] else '—',10,'Mono',INK,'right')


def render():
    obj,panel=data()
    outcomes=obj['results']
    group=outcomes['bridges']
    high=group['high']['orig']
    low=group['selected']['orig']
    check([high['active'],high['correct'],low['active'],low['correct'],low['extra']]==[5,0,5,1,1],'unexpected primary result')
    check([a for a,b in obj['selection'].items() if b['placement']=='low']==['spanA','spanB'],'sites')
    WORK.mkdir(parents=True,exist_ok=True)
    file=WORK/'camera-check.pdf'
    pdf=canvas.Canvas(str(file),pagesize=A4,pageCompression=1,invariant=1)
    pdf.setTitle('Tidal Sight 3.0 | A camera placement check')
    pdf.setAuthor('Tidal')
    pdf.study_pages=1
    pdf.stamp='15 DEC 2026'
    p=Sheet(pdf,1,'Camera placement    /    Additional test','Better counts can still miss the peak')
    p.paragraph(125,'Lowering the camera at two bridges recovered 47 of 76 crossings in the test period. It caught only one of five requests for an extra lane. It also asked once when the reference said to wait.',size=11.35,leading=15.8,lines=3)
    p.title(188,'What each camera suggested')
    p.text(L,209,'Each block is one 128-tick decision. Time runs from left to right.',10.25,'Sans',SUB)
    p.text(R,209,'Right / needed',9.5,'Med',SUB,'right')
    for j,(name,level,title,method) in enumerate([
         ('spanA','high','Bridge A, high','orig'),('spanA','low','Bridge A, low','orig'),
         ('spanB','high','Bridge B, high','orig'),('spanB','low','Bridge B, low','orig'),
         ('side','high','Other road, high','orig'),('side','low','Other road, low','orig'),
         ('side','high','High + memory','memory')]):
        y=233+19*j+5*(j//2 if j<6 else 2)
        line(p,title,panel[name][level][method],y)
    for j,(item,(label,color,symbol)) in enumerate(LEGEND.items()):
        x=L+j*104
        p.rect(x,377,17,14,color)
        p.text(x+8.5,387.5,symbol,9.6,'Bold',SUB if item=='hold' else WHITE,'center')
        p.text(x+24,388,label,9.7,'Med',INK)
    p.paragraph(412,'On the other road the high view caught every request. Remembering the earlier direction of stopped vehicles lost two correct calls and added two false ones. On the bridges, trimming the view to the mapped lanes with memory removed the one correct call.',size=10.5,leading=14.2,lines=4)
    p.title(477,'One camera per site')
    tab=[]
    for k,n,angle in [('bridges','Two bridges','Low'),('side','Other road','High'),('Tornado','Tornado Country','High'),('Alpine','Alpine Villages','High')]:
        m=outcomes[k]['selected'];d=m['orig'];alt=m['mapped']
        tab.append([n,angle,d['polls'],d['active'],d['correct'],d['extra'],alt['extra']])
    p.grid(492,['Setting','Choice','Polls','Needed','Right','Extra','Extra after'],[117,59,50,62,51,50,SPAN-389],tab,sz=10,rh=20,hi=(4,),shade=0)
    p.paragraph(616,'The last column adds direction memory and mapped width. The two quiet cities had no requests in the reference. They can reveal false alarms but cannot test detection of a peak.',size=10.2,leading=13.7,lines=3)
    p.paragraph(665,'Only the first 256 high images guided the choice. Twelve responses at one line in 1,024 ticks without a response at the other suggested a lower view. Each camera restarted for the next 256 images. Independent game records supplied the reference. The second bridge had no active calls.',size=10.2,leading=13.7,lines=4)
    p.text(L,740,'Previously seen sites. No city street changed direction. This replay measures no time saving.',9.95,'Med',TEAL,limit=SPAN)
    p.bottom('regional/commission/evidence/polls.csv    /    comparison.json    /    bridge/evidence/siting')
    pdf.save()
    doc=PdfReader(str(file))
    s=doc.pages[0].extract_text()
    check(len(doc.pages)==1 and len(s)>1000 and '\ufffd' not in s and 'Bridge B' in s,'pdf')
    print(sha256(file.read_bytes()).hexdigest(),file.stat().st_size)


if __name__=='__main__':
    render()
