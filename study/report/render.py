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
    "MTA speeds": "https://www.railwayage.com/wp-content/uploads/2026/01/CBDTP_evaluationreport_FIN_v1-1_123125.pdf#page=31",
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
    return saved(stat['lo'],precision)+" to "+saved(stat['hi'],precision)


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
        self.text(L,807,'13–14 DEC 2026',9.1,'Mono',SUB)
        self.text((L+R)/2,807,'Reversible lanes    /    Simulation results',9.4,'Sans',SUB,'center')
        self.text(R,807,f'{self.number:02}   /   {self.pdf.study_pages:02}',9.4,'Mono',INK,'right')
        self.pdf.showPage()


def signal_page(pdf,s):
    a=s['lights']
    pk=a['peaks']
    b,q=pk['fixed'],pk['aware']
    p=Page(pdf,2,"Cities: Skylines    /    Traffic lights","What changed at the signals?")
    p.paragraph(125,"The timer lent one lane inbound for the morning peak. Every 256 frames, the queue rule checked the last 512 frames. It required at least 8 requests in, at most 3 out, a ratio of at least 3 to 1 and no outbound queue. Both exits had room.",size=11.45,leading=15.6,lines=3)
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
    p.paragraph(328,"Each 256-frame cycle gave the main approaches 144 green frames and the side road 96. Both signals were red for eight frames between phases. The second junction stayed red during the side phase. Outbound cars bypassed the lights.",size=10.4,leading=14,lines=3)
    p.title(389,"Where drivers spent time at 108 versus 12")
    p.text(R,389,"Game frames",9.75,"Sans",SUB,"right")
    rows=[]
    for k,label in [('fixed','Fixed 2/2'),('fixed3','Fixed 3/1'),('clock','Timed'),('aware','Queue rule')]:
        v=pk[k]
        rows.append([label,*[f"{v[name]:,.1f}" for name in ['wait','road','mean','R_p95','C_p95']]])
    p.grid(403,['Policy','Entry wait','On road','Total','Reverse P95','Side P95'],[101,78,78,80,93,R-L-430],
           rows,rh=24,hi=(3,),shade=3,sz=10.9)
    p.paragraph(544,"Entry wait runs from the request until the car appears. On-road time ends at the finish line. Total time includes both. P95 is the time by which 95% of trips finish. The last two columns average the P95 values from each run.",size=10.4,leading=14.1,lines=3)
    p.title(603,"Returning the lane mattered")
    tail=(f"In {q['tail_over']} of {q['vs_fixed']['n']} comparisons with 2/2, reverse or side-road P95 rose by more than 10%." if q['tail_over']
          else f"Neither reverse nor side-road P95 rose by more than 10% in any of the {q['vs_fixed']['n']} comparisons with 2/2.")
    p.paragraph(625,f"Both switching rules restored 2/2 for the evening rush. Over both peaks, the queue rule cut total time by {saved(q['vs_fixed3']['gain'])} compared with permanent 3/1. {tail}",size=10.95,leading=14.5,lines=3)
    p.line(L,670,R,670)
    stats=[s[k]['counts'] for k in ('lights','loads') if k in s]
    n=sum(v['trips'] for v in stats)
    changes=sum(v['changes'] for v in stats)
    gap=min(v['min_gap'] for v in stats)
    p.paragraph(691,f"In {q['reused']} queue runs at 108/12, the same lane carried {q['use']:,} inbound trips and {q['out_after']:,} outbound after return. Across all signal tests, {n:,} trips finished. For each of {changes} changes we closed the lane, let cars clear it, reversed the same three segments and waited 64 frames.",size=10.4,leading=13.85,lines=3)
    p.paragraph(742,f"Cars followed assigned routes in Cities: Skylines 1.21.2-f5 with TM:PE 11.9.4.1 active. We read game data directly. The minimum center distance was {gap:.2f} units for cars 4.35 units long. The test does not measure driver compliance, citywide rerouting or road safety.",size=9.7,leading=13.25,lines=3)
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
    p.paragraph(421,f"On the same road, {ref['n']:,} trips with no other cars present averaged {ref['mean']:.2f} s. The November 2/2 mean was only {delta:.2f} s longer. Live control saved {saved(nov['live']['vs_fixed']['gain'],2)} (95% interval {interval(nov['live']['vs_fixed'],2)}). In {nov['live']['tail_over']} of 120 site-hours, P95 rose over 10% in at least one direction. Waiting for a queue before switching cut this to {nov['guard']['tail_over']} site-hour and saved {saved(nov['guard']['vs_fixed']['gain'],2)}.",size=10.95,leading=15.2,lines=4)
    p.rect(L,495,R-L,121,PINK)
    p.label(L+13,517,"Same November counts, different timing",RUST)
    if 'inbound10' in g:
        ten = g['inbound10']['live']
        guard = g['inbound10']['guard']
        seconds=g['inbound10']['fixed']['mean']-ten['mean']
        p.paragraph(537,f"Using 10-minute inbound counts and unchanged outbound trips, live control saved {seconds:.2f} s per trip, or {saved(ten['vs_fixed']['gain'],2)} (95% interval {interval(ten['vs_fixed'],2)}). P95 rose over 10% in {ten['tail_over']} of 120 site-hours. The stricter rule saved {saved(guard['vs_fixed']['gain'],2)} with no such increases.",x=L+13,w=R-L-26,size=10.65,leading=14.1,lines=3,color=INK)
    p.paragraph(587,f"An artificial rush with 62.5% of traffic expected in the middle half-hour raised live savings to {saved(pulse['live']['vs_fixed']['gain'],2)}. Hourly totals alone cannot predict the benefit.",x=L+13,w=R-L-26,size=10.65,leading=14.1,lines=2,color=INK)
    p.title(641,"How close was the model to real traffic?")
    nyc = g['nyc15']
    q,h=[s['speeds'][k] for k in ('27','28')]
    if any(a['source']!=SOURCES['MTA speeds'] for a in (q,h)):
        raise ValueError("Speed citation")
    p.paragraph(661,f"During weekday mornings in Jan–Oct 2025 (6–10 am), inbound speeds averaged {q['reported_mph']:.1f} mph at Queens Midtown and {h['reported_mph']:.1f} mph at Hugh L. Carey. The timed model gave about {q['nominal_mph']:.1f} mph for both in October (8–9 am weekdays). The roads and hours differ. These results cannot predict local savings.",size=10.15,leading=13.25,lines=3)
    p.paragraph(705,f"In a separate replay of 15-minute Brooklyn–Queens Expressway counts, both rules kept 2/2 in all 16 four-hour windows ({nyc['fixed']['n']:,} crossings). We excluded one day with 26 southbound counts of zero.",size=9.95,leading=13.3,lines=2)
    p.line(L,727,R,727)
    p.text(L,748,"Data",9.5,"Med",SUB)
    x = p.link(L+46,748,"MTA hourly crossings","MTA")
    x = p.link(x+16,748,"MTA zone entries","Zone entries")
    x = p.link(x+16,748,"Tunnel operations, p. 4","MTA operations")
    p.link(x+16,748,"NYC DOT traffic counts","NYC DOT")
    p.text(L,768,"Links",9.5,"Med",SUB)
    x=p.link(L+46,768,"TM:PE 11.9.4.1","TM:PE")
    x=p.link(x+16,768,"Eclipse SUMO 1.29.0 · Reversible lanes","SUMO")
    x=p.link(x+16,768,"TripInfo","TripInfo")
    p.link(x+16,768,"Speeds · Table 2-5","MTA speeds")
    p.foot()


def findings(pdf,s):
    a=s['lights']
    pk=a['peaks']
    q=pk['aware']
    p=Page(pdf,1,"Cities: Skylines    /    Findings","When does a tidal lane help?")
    passed=[count for count,values in ((72,s.get('loads',{}).get('72',{})),(108,a),
                                       (144,s.get('loads',{}).get('144',{})))
            if values and values['peaks']['aware']['vs_fixed']['gain']>=10]
    message=("Only the heaviest of three loads met our 10% target." if passed==[144] else
             "Most of the gain came from waiting less to enter.")
    p.paragraph(125,f"A tidal lane changes direction to serve the heavier flow. At two junctions with traffic lights, our main test used 108 trips one way and 12 the other, then reversed the rush. {message}",size=11.5,leading=15.7,lines=3)
    for x,key,caption in [(L,'vs_fixed','Total saving at 108/12'),(L+267,'road_vs_fixed','Saving after entry at 108/12')]:
        measure=q[key]
        p.text(x,209,saved(measure["gain"]),35.3,"Heavy",TEAL)
        p.text(x,229,caption,12.3,'Med',limit=242)
        if measure['lo'] is not None:
            p.text(x,245,"95% interval   "+interval(measure),10.0,"Sans",SUB,limit=242)
    p.line(L+248,181,L+248,245,LINE)
    p.line(L,257,R,257)
    p.title(284,"How much did demand matter?")
    share=100*(pk['fixed']['wait']-q['wait'])/(pk['fixed']['mean']-q['mean'])
    other=s.get('loads',{}).get('144',{}).get('peaks')
    share_text=f"Before entry, drivers saved {share:.1f}% of the total gain at 108/12."
    if other:
        high=100*(other['fixed']['wait']-other['aware']['wait'])/(other['fixed']['mean']-other['aware']['mean'])
        share_text=f"Less waiting to enter accounted for {share:.1f}% of the gain at 108/12 and {high:.1f}% at 144/12."
    p.paragraph(305,f"Each peak included 12 side trips. Savings compare the queue rule with two lanes each way. {share_text} Low and high loads were follow-ups.",size=10.5,leading=14.5,lines=2)
    samples=[('108 / 12',pk)]
    if 'loads' in s:
        samples=[('72 / 12',s['loads']['72']['peaks']),*samples,('144 / 12',s['loads']['144']['peaks'])]
    rows=[]
    for name,record in samples:
        d=record['aware']
        rows.append([name,*[f"{record[k]['mean']:.1f}" for k in ('fixed','clock','aware')],
                     saved(d['vs_fixed']['gain']),saved(d['road_vs_fixed']['gain'])])
    p.grid(338,['Peak trips','2/2','Timed','Queue','Total saved','After entry'],
           [97,72,72,72,92,R-L-405],rows,rh=27,hi=(4,5),shade=len(rows)//2)
    heavy=s.get('loads',{}).get('144',{}).get('peaks',{}).get('aware',{}).get('road_vs_fixed',{})
    extra=f" At 144/12, the after-entry interval was {interval(heavy,2)}." if heavy.get('lo') is not None else ''
    p.paragraph(464,f"Times are mean frames per trip. We ran {q['vs_fixed']['n']//2} patterns on time and 1,024 frames late. At 108/12, the queue rule beat 2/2 in {q['vs_fixed']['win']} of {q['vs_fixed']['n']} pairs overall and {q['road_vs_fixed']['win']} after entry, our primary measure. Intervals resample only {q['vs_fixed']['blocks']} launches.{extra}",size=10.5,leading=14.4,lines=3)
    p.line(L,506,R,506)
    p.title(533,"Which rule should we use?")
    bal=a['balanced']['clock']['vs_fixed']['gain']
    late=a['late']['aware']['vs_clock']['gain']
    regular=a['on_time']['aware']['vs_clock']['gain']
    gap=q['vs_clock']
    for y,name,detail in [
        (559,"Timing",f"At 108/12, the queue rule took {saved(abs(regular))} longer than the timetable for on-time peaks and saved {saved(late)} for late peaks."),
        (592,"Overall",f"Its {saved(gap['gain'],2)} lead over the timetable was uncertain (95% interval {interval(gap,2)})."),
        (625,"Balanced traffic",f"Keep 2/2. Timed switching added {abs(bal):.1f}% to mean time at 60/60."),
        (654,"Blocked exit","Keep 2/2. In a separate SUMO test, a lane change moved delay to the side road.")]:
        p.text(L,y,name,10.6,'Bold',TEAL,limit=113)
        p.paragraph(y,detail,x=L+122,w=R-L-122,size=10.45,leading=13.4,color=INK,lines=2)
    p.rect(L,690,R-L,83,INK)
    p.label(L+14,711,"A check using real traffic counts",'#91DACA')
    g=s['public']['inbound10']
    p.paragraph(732,f"With {g['fixed']['n']:,} measured New York crossings and 10-minute inbound weights, live control saved {g['fixed']['mean']-g['live']['mean']:.2f} s per trip ({saved(g['live']['vs_fixed']['gain'],2)}) in SUMO. The volumes were observed. All savings in this report are simulated.",x=L+14,w=R-L-28,size=10.85,leading=14.5,lines=3,color=WHITE)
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
    data=s['merge']
    pk=data['peak']
    q=pk['aware']
    p=Page(pdf,3,"Cities: Skylines    /    Entry delay","Did cars move faster on the road?")
    p.paragraph(125,"Without signals, the gain came from a shorter queue before entry. In a single peak, 144 trips went toward the two highways, 12 in reverse and 12 from the side road. The timetable was fastest in every pair.",size=11.45,leading=15.6,lines=3)
    p.text(L,185,'Mean game frames per trip',10,'Med',SUB)
    p.rect(R-184,176,10,10,TEAL)
    p.text(R-124,185,'Wait',10,'Med',SUB,'right')
    p.rect(R-107,176,10,10,'#CBDCE1')
    p.text(R-57,185,'On road',10,'Med',SUB,'right')
    p.text(R,185,'Total',10,'Med',SUB,'right')
    x0=L+86
    unit=(R-x0-195)/pk['fixed']['mean']
    for i,(rule,label) in enumerate([('fixed','Fixed 2/2'),('clock','Timed'),('aware','Queue rule')]):
        y=200+i*33
        v=pk[rule]
        p.text(L,y+15.5,label,10.8,'Med')
        w=unit*v['wait']
        x=x0+w
        p.rect(x0,y,w,23,TEAL)
        p.rect(x,y,unit*v['after_spawn'],23,'#CBDCE1')
        p.text(R-124,y+15.2,f"{v['wait']:.1f}",10.8,'Med',TEAL,'right')
        p.text(R-57,y+15.2,f"{v['after_spawn']:.1f}",10.8,'Med',SUB,'right')
        p.text(R,y+15.6,f"{v['mean']:.1f}",11.2,"Bold",INK,'right')
    p.paragraph(311,f"The queue rule saved {saved(q['vs_fixed']['gain'])} overall (95% interval {interval(q['vs_fixed'])}). Time on the road rose {saved(abs(q['after_spawn_vs_fixed']['gain']))}. With 60 side trips, total savings fell to {saved(data['side']['aware']['vs_fixed']['gain'])}. With 72 main trips and 12 side trips, they fell to {saved(data['light']['aware']['vs_fixed']['gain'])}. All {data['counts']['trips']:,} trips in the four scenarios finished.",size=10.85,leading=14.6,lines=3)
    p.line(L,356,R,356)
    p.title(383,"How much did the entry rule change the result?")
    for x,layout,label in [(L,2,'Fixed   2 / 2'),(L+176,3,'Inbound peak   3 / 1'),(R-161,1,'Outbound peak   1 / 3')]:
        lanes(p,x,409,layout,label)
    p.paragraph(489,"We also tested four isolated lanes. Here a lane could change either way. The dark strip marks the loan. Cars waited for the previous car to move a set distance before entering.",size=10.7,leading=14.6,lines=2)
    settings=[s[k]['peaks']['aware'] for k in ('native','gap12','main','gap27')]
    p.grid(523,['72 vs 12 per peak','6 units','12 units','22 units','27 units'],[155,89,89,89,R-L-422],
           [['Time saved vs 2/2',*[saved(v['vs_fixed']['gain']) for v in settings]]],rh=27,hi=(1,3))
    p.paragraph(597,f"The original 22-unit test covered {s['main']['counts']['trips']:,} trips across four scenarios. After two tighter settings failed the spacing check, a separate test selected six units. With November counts scaled to one car per 50 crossings, average time rose only {saved(abs(s['native']['profile']['aware']['vs_fixed']['gain']),2)} at six units.",size=10.55,leading=14.1,lines=3)
    p.rect(L,648,R-L,105,LIGHT)
    p.label(L+13,668,"Original city   /   Check signal timing first")
    arm=s['watch']['arms']['103']
    red,green=(arm['signals'][k] for k in ('Red','Green'))
    sr,sg=(arm['signals_at_stop'][k] for k in ('Red','Green'))
    p.paragraph(689,f"In Fix the Traffic, road 103 had nearly stopped cars in {sr:,} of {red:,} red samples and {sg} of {green} green samples. The other {s['watch']['samples']-red-green} samples were transitions. Of {arm['movements']} tracked turns, {arm['turns']['15853']} led to road 15853. Both roads had nearly stopped cars at the same time in {s['watch']['source_exit_together']} samples. We left city roads unchanged. The scenario logged missing assets.",x=L+13,w=R-L-26,size=10.6,leading=14.4,color=INK,lines=4)
    p.paragraph(772,"Failed single-lane merges are excluded. Game frames have no assumed conversion to road seconds.",size=9.55,lines=1)
    p.foot()


def render(source,dest,proof=False):
    values=json.loads(source.read_text(encoding='utf8'))
    if not proof:
        for section in ('gap12','gap27','profiles','public','regional','main','census','signals','native',
                        'calibration','merge','diagnostics','engine','sparse','junction_ledger',
                        'speeds','lights','loads','signal_setup','watch'):
            if section not in values:
                raise ValueError("Results incomplete")
    dest.parent.mkdir(exist_ok=True,parents=True)
    pdf=canvas.Canvas(str(dest),pagesize=A4,pageCompression=1)
    pdf.setTitle("Tidal | When does a tidal lane help?")
    pdf.setAuthor("Tidal")
    pdf.setSubject("Controlled Cities: Skylines experiment and SUMO traffic-count replays")
    pages=[findings,signal_page,game_page,junction,public]
    pdf.study_pages=len(pages)
    for draw in pages:
        draw(pdf,values)
    pdf.save()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=ROOT/'study/results/summary.json')
    parser.add_argument("--out",type=Path,default=DEFAULT)
    parser.add_argument("--proof",action="store_true")
    args=parser.parse_args()
    if args.proof and args.out.resolve()==DEFAULT.resolve():
        raise ValueError("A preview needs a separate output")
    render(args.source,args.out,args.proof)
