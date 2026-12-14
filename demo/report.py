"""Build the one-page mod note using the original study's typography and table helpers."""
from pathlib import Path
import sys

from verify import audit, load, journey_totals, validate_changes, MORNING
from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from study.report.render import (
    Page, canvas, A4, L, R, INK, SUB, LINE, PALE, TEAL, RUST
)

BLUE = '#406A91'


def mean(row, key='total_frames'):
    return row[key] / row['trips']


def saving(a, b):
    return 100 * (1 - b['total_frames'] / a['total_frames'])


def queues(page, morning):
    trips = morning['trips']
    a, b = morning['result']
    before, back = morning['changes']
    last = a['last_frame']
    max_wait = max(a['peak_waiting'], b['peak_waiting'])
    top = 15 * ((max_wait + 14) // 15)
    x = lambda f: L + 22 + (R-L-24) * f / last
    y = lambda n: 464 - n * 87 / top
    page.title(348, 'Waiting for admission in the recorded morning run')
    page.text(R,348,'Vehicles',9.7,'Med',SUB,'right')
    page.rect(x(before['opened']),372,x(back['closed'])-x(before['opened']),93,PALE)
    page.text((x(before['opened'])+x(back['closed']))/2,365,'Third inbound lane open',9,'Med',TEAL,'center')
    for n in (0,top//2,top):
        page.text(L+13,y(n)+3,n,8.7,'Sans',SUB,'right')
        page.line(x(0),y(n),x(last),y(n),LINE,.5)
    for policy, row, col in [('fixed',a,BLUE), ('tidal',b,TEAL)]:
        rows = [r for r in trips if r['policy']==policy]
        waiting = journey_totals(rows, row, last)['waiting']
        t = 0
        for i in range(1,last+1):
            if waiting[i]!=waiting[t] or i==last:
                page.line(x(t),y(waiting[t]),x(i),y(waiting[t]),col,1.2)
                page.line(x(i),y(waiting[t]),x(i),y(waiting[i]),col,1.2)
                t=i
    for f in (0,1024,2048,3072,4096,5120):
        page.text(x(f),479,str(f),8.7,'Mono',SUB,'center')
    page.text(L,500,'Simulation frame',9.5,'Sans',SUB)
    for xpos, color, name in [(R-205,BLUE,'Fixed 2+2'),(R-104,TEAL,'Reversible')]:
        page.line(xpos,497,xpos+17,497,color,2)
        page.text(xpos+23,500,name,9.6,'Med',color)


def make(input_dir, out):
    recorded, evening, balanced = (load(input_dir/name) for name in ('recorded','evening','balanced'))
    rows, details, labels = [], [], []
    for name, sample in zip(('Morning','Evening','Balanced'), (recorded,evening,balanced)):
        print(audit(sample))
        a,b = sample['result']
        if name != a['profile']:
            raise ValueError('Unexpected profile')
        saved = f'{saving(a,b):.1f}%' if b['swaps'] else 'No switch'
        rows.append([name, str(a['trips']), f'{mean(a):.1f}', f'{mean(b):.1f}', saved,
                     f"{a['peak_waiting']} / {b['peak_waiting']}", str(b["borrowed"])])
        labels.extend([f'{mean(a):.1f}',f'{mean(b):.1f}'])
        if name!='Balanced':
            direction='out' if name=='Morning' else 'in'
            pair = lambda key: f'{mean(a,key):.1f} / {mean(b,key):.1f}'
            rev = lambda r: r[direction+'_frames']/r[direction+'_trips']
            details.append([name,pair('entry_frames'),pair('road_frames'),f'{rev(a):.1f} / {rev(b):.1f}'])
    m0,m1 = recorded['result']
    first,second = recorded['changes']
    tidal = [r for r in recorded['trips'] if r['policy']=='tidal']
    n1,n2,n3 = validate_changes(recorded['changes'],MORNING,tidal)
    out.parent.mkdir(parents=True,exist_ok=True)
    pdf=canvas.Canvas(str(out),pagesize=A4,pageCompression=1,invariant=1)
    pdf.setTitle('Tidal | Reversible lane demo')
    pdf.setAuthor('Tidal')
    pdf.setSubject('Controlled in-game trips, entry wait and signed lane crossing')
    p=Page(pdf,1,'Cities: Skylines 1    /    Mod demonstration','Where the reversible lane saved time')
    p.paragraph(122,f"Mean trip time fell by {saving(m0,m1):.1f}% in the morning and {saving(*evening['result']):.1f}% in the evening. "
                    "Most of the gain came from shorter entry waits. Both roads received the same requests and vehicle models.",
                size=11.2,leading=15.5,lines=3)
    p.title(179,'One paired run per demand profile')
    p.text(R,179,'Mean time in simulation frames',9.6,'Med',SUB,'right')
    p.grid(192,['Profile','Trips each','Fixed 2+2','Reversible','Saved','Peak queue','Borrowed'],
           [78,65,72,74,62,80,R-L-431],rows,rh=24,hi=(4,),shade=0,sz=10.7)
    p.paragraph(305,'Peak queue shows fixed / reversible requests awaiting admission. Borrowed counts completed trips in the new direction. Both balanced roads stayed at 2+2. Small time differences can arise from scheduling.',
                size=9.7,leading=13.4,lines=2)
    queues(p,recorded)
    p.title(531,'Entry wait, driving time and the opposite direction')
    p.text(R,531,'Fixed / reversible',9.6,'Med',SUB,'right')
    p.grid(543,['Profile','Entry wait','After entry','Opposite direction total'],
           [81,128,130,R-L-339],details,rh=23,sz=10.6)
    p.paragraph(631,'Entry wait includes vehicle creation. Total time runs from request to the finish line. The last column covers outbound trips in the morning and inbound trips in the evening.',size=9.8,leading=13.4,lines=2)
    p.label(L,672,'Same lane, both directions')
    p.paragraph(690,f"In the morning, the controller closed the lane at frame {first['closed']}. It was empty at {first['empty']}. "
                    f"The barrier moved for 576 frames. The game reversed three segments and held the lane for 128 more frames. "
                    f"Segment {first['seg2']} carried {n1} outbound, {n2} inbound and {n3} outbound trips in sequence.",
                size=10.25,leading=13.8,lines=3)
    p.paragraph(749,'Peak demand was synthetic, with 120 requests in one direction and 10 in the other, or 39 each. Game vehicles ran on isolated roads. Control used simulation data only. Citywide savings remain unknown.',
                size=9.9,leading=13,lines=3)
    p.line(L,788,R,788,INK,.8)
    p.text(L,807,'14 DEC 2026',9.1,'Mono',SUB)
    p.text((L+R)/2,807,'Source   /   demo/evidence    ·    trips, changes and results',9.1,'Sans',SUB,'center')
    p.text(R,807,'01   /   01',9.1,'Mono',INK,'right')
    pdf.showPage()
    pdf.save()
    pages=PdfReader(out).pages
    content=pages[0].extract_text()
    if len(pages)!=1 or not all(s in content for s in labels+[str(first['seg2']),str(first['closed']),str(first['empty'])]):
        raise ValueError('PDF text verification failed')
    print(out)


if __name__=='__main__':
    make(HERE / 'evidence',ROOT / 'output/pdf/Tidal-Show-Results.pdf')
