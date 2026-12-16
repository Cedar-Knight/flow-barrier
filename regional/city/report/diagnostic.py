"""Diagnose missed counts separately from the frozen placement study."""
from layout import *
from hashlib import sha256

def sample(run):
    base=E/'depth'/run
    meta=load(base/'summary.json')
    stock=load(base/'slow.json')
    extra=load(base/'instant.json')
    frames=table(base/'frames.csv')
    groups={r['group']:r for r in table(base/'coverage.csv')}
    why={r['reason']:int(r['observations']) for r in table(base/'attribution.csv')}
    require(meta['frames']==stock['frames']==len(frames)==extra['frames'] and
            sum(int(r['ground']) for r in frames)==int(groups['all']['support'])==meta['road'] and
            sum(why.values())==meta['observations'] and int(groups['all']['correct'])==why['road'],'Depth sample')
    selected=load(base/'mismatch.json')
    picture=base/'mismatch.png'
    shot=selected['sample']
    require(sha256(picture.read_bytes()).hexdigest()==selected['png'] and shot in frames and
            shot['stock_delta']!='0','Missing count example')
    return dict(meta=meta,stock=stock,extra=extra,groups=groups,why=why,shot=shot,picture=picture)

def diagnostic_page(p,runs):
    p.title(8,'Camera check    /    Independent labels','Can one image recover missed vehicles?',
            'The tracker needs a second sighting. We also tested adding strong single detections to the count only.')
    trials=[sample(run) for run in runs]
    require(len(trials)==2 and len(set(x['extra']['rule'] for x in trials))==1,'Correction changed')
    names=['Trial road','Second approach']
    p.box(37,128,768,23,INK)
    at=[47,166,355,433,511,595,703,794]
    for i,label in enumerate(('Sample','Counting rule','Exact with traffic','Under','Over','MAE','Matched','Reported')):
        p.text(at[i],144,label,10.1,BOLD,PAPER,'left' if i<2 else 'right')
    for j,d in enumerate(trials):
        m=d['meta'];s=d['stock'];e=d['extra'];w=d['why']
        for k,(method,item,exact,mae,matches,reported) in enumerate((
             ('Tracks',s,s['exact_nonempty'],m['stock_mae'],w['road'],m['observations']),
             ('Plus boxes',e,e['nonempty_exact'],e['mae'],e['correct'],e['total']))):
            y=151+(j*2+k)*22
            if k:p.box(37,y,768,22,COOL)
            for i,value in enumerate((names[j],method,f"{exact} / {s['nonempty']}",item['under'],item['over'],
                                      f"{mae:.3f}",f"{matches} / {m['road']}",reported)):
                p.text(at[i],y+15,value,10.4,REG if i<2 else NUM,INK,'left' if i<2 else 'right')
    p.rule(37,239,768)
    p.para(37,255,"Exact with traffic excludes empty images. Under and Over count missing and excess vehicles per image, summed separately. MAE is mean absolute error over all images. Matched requires the correct side and box overlap of at least 0.50 IoU. Reported includes every estimate.",
           764,10.1,13.3,MUTED,2)
    for j,d in enumerate(trials):
        x=37+390*j
        m=d['meta'];s=d['stock'];e=d['extra'];g=d['groups'];w=d['why']
        example=d['shot']
        p.section(x,293,('Development' if j==0 else 'Frozen rule')+f"    /    {m['frames']} images, {m['frames']-s['nonempty']} empty")
        p.image(x,304,209,d['picture'],size=(640,360))
        p.text(x+221,319,'Tracker example',10.7,BOLD)
        p.text(x+221,337,f"Road count   {example['ground']}",10.4,REG,MUTED)
        p.text(x+221,354,f"Reported       {example['observations']}",10.4,REG,MUTED)
        p.text(x+221,371,f"Tick    {float(example['tick']):,.1f}",10.2,NUM,MUTED)
        p.text(x+221,395,f"Run total, obscured   {g['obscured']['support']}",10.1,REG)
        p.text(x+221,411,f"Run total, hidden       {g['hidden']['support']}",10.1,REG)
        if not s['slow']:
            note=f"Only {s['paired']} of {m['road']} targets appeared in eligible consecutive images. None were slow. The new rule recovered {e['correct']-w['road']} matches in this sample, which informed its design."
        else:
            note=f"The tracker identified {s['caught']} of {s['slow']} slow repeat observations. It also flagged {s['false']} moving targets as slow. For {s['unconfirmed']} slow calls we could not confirm a matching repeat."
        p.para(x,440,note,373,10.3,13.3,INK,3)
    p.rule(37,479,768)
    p.para(37,498,"Five cameras per run. We compared every sixth accepted image with a separate render. We counted vehicles 14–40 m ahead. Slow means under 0.10 m per tick across adjacent observations. Repeated images can include the same vehicle. The added boxes carry no speed or line crossings. Neither rule authorised a lane change. These runs are excluded from camera timing.",
           768,10.7,14.5,INK,3)
    p.end('Source   /   depth/'+runs[0]+' and depth/'+runs[1]+'    |    frames.csv, instant_counts.csv, occupancy.csv and slow.json')
