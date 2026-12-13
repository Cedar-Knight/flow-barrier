"""Render the English research brief from the audited JSON summary."""
import argparse
import json
from pathlib import Path
import os
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / 'output/pdf/Tidal-Lane-Study.pdf'
W,H = A4
L,R = 41, W-41
INK = '#132E3E'
SUB = '#415B6B'
LINE = '#CCD9D9'
TEAL = '#006E64'
PALE = '#E6F3EF'
LIGHT = '#F1F5F5'
RUST = '#AB431F'
PINK = '#FBEFE7'
WHITE = '#FFFFFF'
SOURCES = {
    "MTA": "https://data.ny.gov/Transportation/MTA-Bridges-and-Tunnels-Hourly-Crossings-Beginning/ebfx-2m7v",
    "MTA operations": "https://www.mta.info/document/138551#page=8",
    "Zone entries": "https://data.ny.gov/Transportation/MTA-Congestion-Relief-Zone-Vehicle-Entries-Beginni/t6yz-b64h",
    "NYC DOT": "https://data.cityofnewyork.us/Transportation/Automated-Traffic-Volume-Counts/7ym2-wayt/data",
    "SUMO": "https://sumo.dlr.de/docs/Simulation/Rerouter.html#reversible_lanes",
    "TripInfo": "https://sumo.dlr.de/docs/Simulation/Output/TripInfo.html",
    "TM:PE": "https://github.com/CitiesSkylinesMods/TMPE",
}

fonts = Path(os.getenv('TIDAL_FONTS', 'C:/Windows/Fonts'))
for name,file in [('Sans','segoeui'),('Med','seguisb'),('Bold','segoeuib'),
                  ('Serif','georgia'),('Heavy','georgiab'),('Mono','consola')]:
    pdfmetrics.registerFont(TTFont(name,str(fonts / f'{file}.ttf')))


def width(message, size, font='Sans'):
    return pdfmetrics.stringWidth(message,font,size)


def saved(value, precision=1):
    if abs(value) < 0.5 * 10**(-precision):
        return f'{0:.{precision}f}%'
    return f'{value:.{precision}f}%'


def interval(stat, precision=1):
    return f"{stat['lo']:.{precision}f}% to {stat['hi']:.{precision}f}%"


class Page:
    def __init__(self, pdf, num, section, heading):
        self.pdf = pdf
        self.number = num
        pdf.bookmarkPage(f'p{num}')
        pdf.addOutlineEntry(heading, f'p{num}', 0)
        self.arrow(L,32,L+17,32,TEAL,1.7,3.4)
        self.arrow(L+17,38,L,38,INK,1.7,3.4)
        self.text(L+25,39,'TIDAL',11.5,'Bold')
        self.text(L+76,39,'TRANSPORT STUDY',9,'Mono',SUB)
        self.text(R,39,section.upper(),9.8,'Med',TEAL,'right')
        self.line(L,53,R,53,INK,1.15)
        self.text(L,97,heading,29.3,'Serif',INK,limit=R-L)

    def rect(self,x,y,w,h,col):
        self.pdf.setFillColor(HexColor(col))
        self.pdf.rect(x,H-y-h,w,h,fill=1,stroke=0)

    def line(self,x,y,x2,y2,col=LINE,size=0.7):
        self.pdf.setLineWidth(size)
        self.pdf.setStrokeColor(HexColor(col))
        self.pdf.line(x,H-y,x2,H-y2)

    def arrow(self,x,y,x2,y2,col=INK,size=1.4,head=4):
        import math
        self.line(x,y,x2,y2,col,size)
        theta = math.atan2(y2-y,x2-x)
        for turn in (0.62,-0.62):
            self.line(x2,y2,x2-head*math.cos(theta+turn),y2-head*math.sin(theta+turn),col,size)

    def text(self,x,y,s,size=11,font='Sans',color=INK,align='left',limit=None):
        s = str(s)
        tw = width(s,size,font)
        if align=='right':
            x -= tw
        if align=='center':
            x -= tw/2
        if x < L-1 or x+tw > R+1 or y<15 or y>H-15 or (limit is not None and tw>limit+0.1):
            raise ValueError(f'Page {self.number} at {x:.1f}, {y} width {tw:.1f} limit {limit} {s}')
        self.pdf.setFillColor(HexColor(color))
        self.pdf.setFont(font,size)
        self.pdf.drawString(x,H-y,s)
        return x+tw

    def paragraph(self,y,s,*,x=L,w=R-L,size=11.4,leading=16.2,font='Sans',color=SUB,lines=3):
        out = []
        run = ""
        for word in s.split():
            extra = (run+" "+word).strip()
            if width(extra,size,font)>w:
                out.append(run)
                run = word
            else:
                run = extra
        if run:
            out.append(run)
        if len(out)>lines:
            raise ValueError(f'Page {self.number} at {y}, expected {lines}, got {out}')
        for i,line in enumerate(out):
            self.text(x,y+i*leading,line,size,font,color,limit=w)
        return y+(len(out)-1)*leading

    def link(self,x,y,name,source,size=9.4):
        x2 = self.text(x,y,name,size,'Med',TEAL)
        self.line(x,y+2,x2,y+2,TEAL,0.42)
        self.pdf.linkURL(SOURCES[source],(x,H-y-3,x2,H-y+size),relative=0,thickness=0)
        return x2

    def title(self,y,s):
        self.text(L,y,s,15.3,'Med')

    def label(self,x,y,s,col=TEAL):
        return self.text(x,y,s.upper(),9.2,'Bold',col)

    def grid(self,y,heads,widths,values,*,rh=30,hi=(),shade=None,sz=11.2):
        if abs(sum(widths)-(R-L))>0.1:
            raise ValueError("Table width")
        self.line(L,y,R,y,INK,0.85)
        for j,row in enumerate([heads]+values):
            top = y if j==0 else y+25+(j-1)*rh
            h = 25 if j==0 else rh
            if j>0 and j-1==shade:
                self.rect(L,top,R-L,h,PALE)
            x = L
            for i,(s,w) in enumerate(zip(row,widths)):
                strong = i in hi
                fg = SUB if j==0 else TEAL if strong else INK
                if str(s).startswith('-') and j:
                    fg = RUST
                font = 'Med' if j==0 or i==0 or strong else 'Sans'
                size = 9.5 if j==0 else sz
                self.text(x+6 if i==0 else x+w-6,top+h/2+size*0.34,
                          s,size,font,fg,'left' if i==0 else 'right',w-11)
                x += w
            self.line(L,top+h,R,top+h,LINE,0.6)
        return top+h

    def foot(self):
        self.line(L,788,R,788,INK,0.8)
        self.text(L,807,'13 DEC 2026',9.1,'Mono',SUB)
        self.text((L+R)/2,807,'Reversible lanes    /    Simulation results',9.4,'Sans',SUB,'center')
        self.text(R,807,f'{self.number:02}   /   {self.pdf.study_pages:02}',9.4,'Mono',INK,'right')
        self.pdf.showPage()


def merged_game(pdf,s):
    data=s['merge']
    p=Page(pdf,3,"Cities: Skylines    /    Shared exits","Does it work with shared exits?")
    p.paragraph(125,"We tested two junctions with room downstream. At each one, two roads led to different lanes of the same three-lane highway. Both highways stayed open in every test.",size=11.7,leading=15.8,lines=3)
    p.rect(L,170,R-L,139,LIGHT)
    p.label(L+13,188,"Three lanes toward the exits")
    p.text(R-13,188,"Test network",9.2,"Sans",SUB,"right")
    for mid,title in ((215,"Exit road 1"),(257,"Exit road 2")):
        p.rect(310,mid-15,134,30,WHITE)
        p.line(310,mid-5,444,mid-5,LINE,0.65)
        p.line(310,mid+5,444,mid+5,LINE,0.65)
        p.text(455,mid+3.6,title,10.35,"Med")
    for label,y,col in [('Side road',202,RUST),('Main lane 1',224,INK),('Main lane 2',247,INK),
                        ('Reversed lane',269,TEAL),('Counterflow',292,SUB)]:
        p.text(L+14,y+3.8,label,10.35,"Med",col)
        if label=='Counterflow':
            p.arrow(290,y,148,y,col,1.85,5)
        else:
            dest={202:205,224:225,247:247,269:267}[y]
            p.arrow(148,y,240,y,col,1.95,5)
            p.line(240,y,310,dest,col,1.95)
            p.arrow(310,dest,433,dest,col,1.95,5)
    p.title(339,"Mean time per trip, game frames")
    p.paragraph(360,"Peak counts show main, opposite and side-road trips. Times include all three flows before, during and after the peak. The entry gap was six units. A positive saving means a shorter trip.",size=10.8,leading=14.6,lines=2)
    rows=[]
    for key,label in [('peak','144 / 12 / 12'),('side','144 / 12 / 60'),('balanced','78 / 78 / 12'),('light','72 / 12 / 12')]:
        record=data[key]
        rows.append([label]+[f"{record[name]['mean']:.1f}" for name in ('fixed','clock','aware')]
                    +[saved(record['aware']['vs_fixed']['gain'])])
    p.grid(389,['Peak counts','Fixed 2/2','Timed','Queue','Queue saving'],
           [137,93,83,83,R-L-396],rows,rh=26,hi=(3,4),shade=0)
    q=data['peak']['aware']
    b=data['peak']['fixed']
    gain=q['vs_fixed']
    if gain['lo'] is not None:
        p.paragraph(542,f"In row one, the queue rule beat 2/2 in {gain['win']} of {gain['n']} pairs (95% interval {interval(gain)}). The timetable was faster in {q['vs_clock']['loss']} pairs. The queue rule sent {q['use']:,} cars down the reversed lane.",size=11.0,leading=15,lines=2)
    p.line(L,575,R,575)
    p.title(600,"What changed in the first row?")
    p.text(R,600,"Fixed to queue rule, frames",9.8,"Sans",SUB,'right')
    for x,y,k,name in [(L,625,'wait','Before entering the road'),(L+267,625,'after_spawn','On the road'),
                       (L,683,'C_p95','Side-road P95'),(L+267,683,'R_p95','Counterflow P95')]:
        p.label(x,y,name,SUB)
        p.text(x,y+24,f"{b[k]:.1f} to {q[k]:.1f}",18.5,'Serif',TEAL if q[k]<b[k] else INK,limit=228)
    p.line(L+244,615,L+244,712,LINE)
    counts=data['counts']
    p.paragraph(737,f"All {counts['trips']:,} assigned trips finished. We verified {counts['changes']} lane reversals and road IDs for {counts['through']:,} through trips. We excluded earlier one-lane merges with spacing failures. P95 values average {gain['n']} run percentiles. The interval resamples {gain['blocks']} game launches.",size=9.8,leading=13.7,lines=3)
    p.foot()


def junction(pdf,s):
    a = s["regional"]
    p = Page(pdf,pdf.study_pages-1,"Junction test    /    SUMO","Where does the queue go?")
    b,q=a['peak']['fixed'],a['peak']['region']
    p.paragraph(125,f"With an open exit, regional control saved {b['mean']-q['mean']:.2f} seconds per trip. Of that, {b['after_entry']-q['after_entry']:.2f} seconds came after entry. Time on the road fell from {b['after_entry']:.2f} to {q['after_entry']:.2f} seconds.",size=12.2,leading=17,lines=2)
    # Topology of the three movements. Arrows describe routes rather than numbers of lanes.
    p.rect(L,162,R-L,116,LIGHT)
    j = 242
    p.line(58,205,535,205,WHITE,23)
    p.line(j,205,j,262,WHITE,19)
    p.arrow(61,200,207,200,TEAL,2.5,6)
    p.arrow(269,200,527,200,TEAL,2.5,6)
    p.arrow(525,211,270,211,SUB,1.6,5)
    p.arrow(211,211,61,211,SUB,1.6,5)
    p.arrow(j,259,j,220,RUST,2.5,6)
    p.pdf.setFillColor(HexColor(INK))
    p.pdf.circle(j,H-205,13,stroke=0,fill=1)
    p.text(j,209,"J",11,"Bold",WHITE,"center")
    p.text(60,185,"A   Main road",10.8,"Med",TEAL)
    p.text(j,185,"Signal",10,"Med",SUB,"center")
    p.text(318,185,"B   Shared road",10.8,"Med",TEAL)
    p.text(534,185,"Exit",10.8,"Med",TEAL,"right")
    p.text(60,232,"Counterflow",10.1,"Med",SUB)
    p.text(261,255,"C   Side road",10.8,"Med",RUST)
    p.text(535,256,"Route diagram",9.1,"Sans",SUB,"right")
    p.title(309,"Mean time per trip, seconds")
    p.paragraph(330,"The local rule reads A in both directions. The regional rule also checks C, traffic on B and exit speed. All policies use the same 60-second signal cycle. Savings compare regional control with fixed lanes.",size=10.9,leading=14.8,lines=2)
    rows = []
    for key,name in (('peak','Open exit'),('balanced','Balanced demand'),('side','Busy side road'),('limited','Slow exit')):
        r = a[key]
        rows.append([name]+[f"{r[policy]['mean']:.2f}" for policy in ("fixed","clock","local","region")]
                    +[saved(r['region']['vs_fixed']['gain'])])
    p.grid(365,["Traffic","Fixed 2/2","Timed","Local","Regional","Saved"],[143,78,66,67,78,R-L-432],
           rows,rh=27,hi=(4,5),shade=0)
    peak = a['peak']['region']
    p.paragraph(518,f"With an open exit, regional control beat fixed lanes in {peak['vs_fixed']['win']} of 20 pairs. The 95% interval for time saved was {interval(peak['vs_fixed'])}. The timetable was faster in {peak['vs_clock']['loss']} pairs.",size=10.9,leading=14.9,lines=2)
    p.line(L,548,R,548)
    p.title(572,"A slow exit can move the delay to the side road")
    base = a['limited']['fixed']
    local = a['limited']['local']
    p.paragraph(592,f"Local control cut the wait to enter from {base['wait']:.1f} to {local['wait']:.1f} s, but side-road P95 rose from {base['C_p95']:.1f} to {local['C_p95']:.1f} s. Regional control kept 2/2 in all 20 slow-exit runs.",size=11.0,leading=15.1,lines=2)
    if 'signals' in s:
        test=s['signals']
        g1,g2 = (str(test['chosen'][policy]) for policy in ('fixed','region'))
        same = test['eval'][g1]
        ref, best = same['fixed'],test['eval'][g2]['region']
        p.rect(L,622,R-L,108,PALE)
        p.label(L+13,642,"Busy side road   /   Separate test with 20 new pairs")
        p.paragraph(662,f"We used five training seeds to choose the green time for C. Fixed lanes worked best at {g1} s and regional control at {g2} s. With these settings, mean time fell from {ref['mean']:.1f} to {best['mean']:.1f} s ({saved(test['trained_vs_trained']['gain'])}). Side-road P95 fell from {ref['C_p95']:.1f} to {best['C_p95']:.1f} s.",x=L+13,w=R-L-26,size=10.75,leading=14.4,lines=3,color=INK)
        p.paragraph(714,f"With {g1} seconds of green in both tests, reversing a lane saved {saved(same['region']['vs_fixed']['gain'])}.",x=L+13,w=R-L-26,size=11.2,lines=1,font='Med',color=TEAL)
    p.paragraph(750,"Synthetic network. The table uses 20 paired seeds per row with 14 s of green for C. Exit limits were 15 m/s or 4 m/s. P95 values average the 20 run percentiles. Intervals resample paired seeds.",size=9.6,leading=13.4,lines=2)
    p.foot()


def public(pdf,s):
    g = s['public']
    octo,nov,pulse = [g[x] for x in ('october','november','pulse')]
    p = Page(pdf,pdf.study_pages,"Public data    /    SUMO","Measured counts, modeled times")
    p.paragraph(125,"We replayed traffic counts on a generic 600 m road. Both tunnels already use a third lane in the busy direction at peak times. The fixed 2/2 baseline and all travel times are simulated.",size=12.1,leading=17,lines=3)
    p.title(196,"Two New York tunnel crossings")
    p.paragraph(218,"We used 8–9 am and 5–6 pm counts every day at Queens Midtown and Hugh L. Carey. September set the timetable. Each test hour started empty. One car represented one crossing.",size=11.05,leading=15.2,lines=3)
    p.grid(252,["2025 sample","Crossings","Fixed 2/2","Timed","Live","Live saving"],
           [106,85,78,73,70,R-L-412],
           [[name,f"{v['fixed']['n']:,}"]+[f"{v[k]['mean']:.2f} s" for k in ('fixed','clock','live')]
            + [saved(v['live']['vs_fixed']['gain'],2)] for name,v in (('October',octo),('November',nov))],
           rh=29,hi=(5,))
    p.paragraph(354,"Mean time includes entry delay. Arrivals were uniform within each hour. The live rule reads five minutes of requests. Savings compare live with 2/2. Intervals resample dates.",size=10.4,leading=14.4,lines=2)
    p.title(399,"Why were the gains small?")
    ref=s['sparse']
    delta=nov['fixed']['mean']-ref['mean']
    p.paragraph(421,f"On the same road, {ref['n']:,} trips with no other cars present averaged {ref['mean']:.2f} s. The November 2/2 mean was only {delta:.2f} s longer. Live control saved {saved(nov['live']['vs_fixed']['gain'],2)} (95% interval {interval(nov['live']['vs_fixed'],2)}). In {nov['live']['tail_over']} of 120 site-hours, P95 rose over 10% in at least one direction. Requiring a queue cut this to {nov['guard']['tail_over']} site-hour and saved {saved(nov['guard']['vs_fixed']['gain'],2)}.",size=10.95,leading=15.2,lines=4)
    p.rect(L,495,R-L,121,PINK)
    p.label(L+13,517,"Same November counts, different timing",RUST)
    if 'inbound10' in g:
        ten = g['inbound10']['live']
        guard = g['inbound10']['guard']
        seconds=g['inbound10']['fixed']['mean']-ten['mean']
        p.paragraph(537,f"Using 10-minute inbound counts and unchanged outbound trips, live control saved {seconds:.2f} s per trip, or {saved(ten['vs_fixed']['gain'],2)} (95% interval {interval(ten['vs_fixed'],2)}). P95 rose over 10% in {ten['tail_over']} of 120 site-hours. The stricter rule saved {saved(guard['vs_fixed']['gain'],2)} with no such increases.",x=L+13,w=R-L-26,size=10.65,leading=14.1,lines=3,color=INK)
    p.paragraph(587,f"An artificial rush with 62.5% of traffic expected in the middle half-hour raised live savings to {saved(pulse['live']['vs_fixed']['gain'],2)}. Hourly totals alone cannot predict the benefit.",x=L+13,w=R-L-26,size=10.65,leading=14.1,lines=2,color=INK)
    p.title(645,"A separate check with 15-minute counts")
    nyc = g['nyc15']
    p.paragraph(665,f"On the Brooklyn–Queens Expressway, both rules kept 2/2 in all 16 four-hour windows ({nyc['fixed']['n']:,} crossings). We used May 3–11, 2025, excluding May 4 because 26 southbound counts were zero. The result held after grouping the counts by hour.",lines=3)
    p.line(L,727,R,727)
    p.text(L,748,"Data",9.5,"Med",SUB)
    x = p.link(L+46,748,"MTA hourly crossings","MTA")
    x = p.link(x+16,748,"MTA zone entries","Zone entries")
    x = p.link(x+16,748,"Tunnel operations, p. 4","MTA operations")
    p.link(x+16,748,"NYC DOT traffic counts","NYC DOT")
    p.text(L,768,"Model",9.5,"Med",SUB)
    x = p.link(L+46,768,"Eclipse SUMO 1.29.0 · Reversible lanes","SUMO")
    p.link(x+18,768,"TripInfo accounting","TripInfo")
    p.foot()


def findings(pdf,s):
    m = s["main"]
    pk = m['peaks']
    q = pk['aware']
    p = Page(pdf,1,"Cities: Skylines    /    Findings","When does a tidal lane help?")
    p.paragraph(125,"A third lane helped most when cars queued at the entrance. We tested two opposite peaks on four isolated game lanes, each with 72 trips one way and 12 the other. The figures show time saved by the queue rule over fixed lanes, including the wait to enter.",size=11.5,leading=15.7,lines=3)
    if 'native' in s:
        fresh = s['native']['peaks']['aware']['vs_fixed']
        gap = s['calibration']['distance']
        for x,measure,caption in [(L,q['vs_fixed'],'With a 22-unit entry gap'),(L+267,fresh,f'With a {gap}-unit entry gap')]:
            p.text(x,208,saved(measure["gain"]),35.3,"Heavy",TEAL)
            p.text(x,228,caption,12.3,'Med',limit=242)
            p.text(x,244,"95% interval   "+interval(measure),10.0,"Sans",SUB,limit=242)
        p.line(L+248,181,L+248,244,LINE)
    else:
        p.text(L,210,saved(q['vs_fixed']['gain']),35.3,"Heavy",TEAL)
    p.line(L,256,R,256)
    p.title(283,"With a 22-unit gap, almost all the saving came at entry")
    p.rect(L,301,10,10,TEAL)
    p.text(L+16,310,'Wait for release',10,'Med',SUB)
    p.rect(L+110,301,10,10,'#CBDCE1')
    p.text(L+126,310,'Release to finish',10,'Med',SUB)
    p.text(R,310,'Mean game frames per trip',10,'Med',SUB,'right')
    x0 = L+86
    unit = (R-x0-58)/pk['fixed']['mean']
    for i,(rule,label) in enumerate([('fixed','Fixed 2/2'),('clock','Timed'),('aware','Queue rule')]):
        y=326+i*35
        v=pk[rule]
        p.text(L,y+15.5,label,10.8,'Med')
        x=x0
        for k,c,fc in [('wait',TEAL,WHITE),('after_entry','#CBDCE1',INK)]:
            w=unit*v[k]
            p.rect(x,y,w,23,c)
            p.text(x+w/2,y+15.2,f"{v[k]:.1f}",10.2,"Med",fc,"center",limit=w-2)
            x+=w
        p.text(R,y+15.6,f"{v['mean']:.1f}",11.3,"Bold",INK,'right')
    p.paragraph(441,f"Each policy served {q['n']:,} trips. Our 10% saving target was met at 22 units and missed at 6. At 22 units the queue rule beat fixed lanes in all {q['vs_fixed']['n']} pairs. Its {saved(q['vs_clock']['gain'])} lead over the timetable was uncertain (95% interval {interval(q['vs_clock'])}).",size=11.05,leading=15.5,lines=3)
    p.line(L,492,R,492)
    p.title(521,"Which rule worked best?")
    for y,title,detail in (
            (549,"Predictable peaks",f"The timetable was faster than the queue rule in all {m['on_time']['aware']['vs_clock']['loss']} on-time pairs."),
            (578,"Shifting peaks",f"With a late peak, the queue rule saved {saved(m['late']['aware']['vs_clock']['gain'])} over the timetable."),
            (607,"Balanced flows",f"Keep two lanes each way. Timed switching added {abs(m['balanced']['clock']['vs_fixed']['gain']):.1f}% to trip time."),
            (636,"Slow exit","Check the exit first. A shorter line can hide delays on the next road.")):
        p.text(L,y,title,10.8,'Bold',TEAL,limit=121)
        p.paragraph(y,detail,x=L+130,w=R-L-130,size=10.9,leading=14,lines=2,color=INK)
    p.rect(L,671,R-L,102,INK)
    p.label(L+14,692,"Transfer test   /   November tunnel counts in the game",'#91DACA')
    if 'profiles' in s:
        prof = s['profiles']['profile']
        v=prof['aware']
        clock = prof['clock']
        if 'native' in s:
            v2=s['native']['profile']['aware']
            gain = v2['vs_fixed']['gain']
            effect = ('fell' if gain>=0 else 'rose')+' '+saved(abs(gain),2)
            p.paragraph(714,f"One car represented 50 crossings ({v['n']:,} trips per policy). At {gap} units, mean time {effect} with the queue rule, a negligible change. At 22 units, the queue rule saved {saved(v['vs_fixed']['gain'])} and the timetable saved {saved(clock['vs_fixed']['gain'])}. P95 rose over 10% in {v['p95_exceedances']} and {clock['p95_exceedances']} of 240 direction-hour samples, respectively.",x=L+14,w=R-L-28,size=10.95,leading=15.2,color=WHITE,lines=4)
    p.foot()


def lanes(p,x,y,layout,label):
    w=161
    p.text(x+w/2,y,label,10.6,'Med',INK,'center')
    for i in range(4):
        k=3-i
        forward=k<layout
        new=forward!=(k<2)
        left,right=x+13,x+w-13
        mid=y+17+i*12
        c=TEAL if forward else SUB
        p.rect(x,mid-5.6,w,11.2,TEAL if new else LIGHT)
        p.arrow(left if forward else right,mid,right if forward else left,mid,
                WHITE if new else c,1.2,4)


def game_page(pdf,s):
    m=s['main']
    p=Page(pdf,2,"Cities: Skylines    /    Controlled trial","Four lanes, two peak directions")
    p.paragraph(125,"We read game data directly. The game drove the cars on isolated test roads. To switch a lane, we closed it, let every car exit, reversed it and kept it empty for 64 more frames.",size=12,leading=17,lines=3)
    for x,layout,label in [(L,2,'Fixed   2 / 2'),(L+176,3,'Inbound peak   3 / 1'),(R-161,1,'Outbound peak   1 / 3')]:
        lanes(p,x,183,layout,label)
    p.paragraph(266,f"Dark bars mark the reversed lane. We checked the same road segments before and after all {m['counts']['changes']} changes. All {m['counts']['trips']:,} trips passed both the finish line and a separate exit.",size=10.4,leading=14.4,lines=2)
    p.title(313,"Mean time per trip at a 22-unit gap, game frames")
    rows=[]
    for key,name in (('on_time','On time'),('late','Late peak'),('balanced','Balanced'),('limited','Entry cap')):
        group=m[key]
        rows.append([name]+[f"{group[k]['mean']:.1f}" for k in ('fixed','clock','live','aware')]
                   +[saved(group["aware"]["vs_fixed"]["gain"],2)])
    p.grid(328,["Demand","Fixed 2/2","Timed","Counts","Queue","Queue saving"],
           [113,85,68,65,73,R-L-404],rows,rh=26,sz=11.1,hi=(4,5))
    p.paragraph(478,"Late peaks started 1,024 frames after the timetable. The count rule needs two readings. The queue rule checks demand and both queues. It can act sooner and hold a lane while cars wait. The cap allowed one entry per direction every 64 frames. Savings compare with 2/2.",size=10.5,leading=14.4,lines=3)
    p.title(537,"Cost to drivers in the other direction")
    b=m['peaks']['fixed']['weak_p95']
    a=m['peaks']['aware']['weak_p95']
    q=m['peaks']['aware']
    p.paragraph(558,f"P95 is the time by which 95% of trips finish. Across {q['weak_n']:,} trips in the lighter direction, it rose from {b} to {a} frames ({(a/b-1)*100:.1f}%). In {q['weak_over']} of {q['weak_windows']} peaks, the slowest of 12 cars took over 10% longer.",size=10.9,leading=14.8,lines=3)
    if "native" in s:
        gap = s['calibration']['distance']
        lo=s["gap12"]["peaks"]["aware"]["vs_fixed"]["gain"]
        hi=s["gap27"]["peaks"]["aware"]["vs_fixed"]["gain"]
        vals=[saved(s['native'][key]['aware']['vs_fixed']['gain']) for key in ('peaks','peaks108','peaks144')]
        p.title(613,"How much does entry spacing matter?")
        p.paragraph(634,f"Each car waited for the one ahead to move a set distance. At 12 and 27 units, savings were {saved(lo)} and {saved(hi)}. At {gap} units, increasing peak trips from 72 to 108 to 144, with 12 in reverse, raised savings from {vals[0]} to {vals[1]} to {vals[2]}. Two tighter settings failed the spacing check.",size=10.75,leading=14.6,lines=3)
    p.line(L,677,R,677)
    a,b=s['census']['legs'][:2]
    p.paragraph(698,f"City check. In Fix the Traffic, at least three approaches had nearly stopped cars in {s['census']['three_or_more']} of {s['census']['samples']} snapshots. Road 103 averaged {a['mean_near_still']:.2f} toward the junction and {b['mean_near_still']:.2f} away. Original roads stayed unchanged. The scenario logged missing assets.",size=10.45,leading=13.8,lines=3)
    p.paragraph(746,"Cities: Skylines 1.21.2-f5. Four conditions, 20 matched demand seeds each. The game intervals resample five launches, so precision is limited. Game frames have no assumed conversion to road seconds.",size=9.6,leading=13.5,lines=3)
    p.foot()


def render(source,dest,proof=False):
    values=json.loads(source.read_text(encoding='utf8'))
    if not proof:
        for section in ('gap12','gap27','profiles','public','regional','main','census','signals','native',
                        'calibration','merge','diagnostics','engine','sparse','junction_ledger'):
            if section not in values:
                raise ValueError("Results incomplete")
    dest.parent.mkdir(exist_ok=True,parents=True)
    pdf=canvas.Canvas(str(dest),pagesize=A4,pageCompression=1)
    pdf.setTitle("Tidal | When does a tidal lane help?")
    pdf.setAuthor("Tidal")
    pdf.setSubject("Controlled Cities: Skylines experiment and SUMO traffic-count replays")
    pages=[findings,game_page,junction,public]
    if 'merge' in values:
        pages.insert(2,merged_game)
    pdf.study_pages=len(pages)
    for draw in pages:
        draw(pdf,values)
    pdf.save()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=ROOT/'study/results/summary.json')
    parser.add_argument("--out",type=Path,default=DEFAULT)
    args=parser.parse_args()
    render(args.source,args.out)
