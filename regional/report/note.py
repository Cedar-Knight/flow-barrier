"""Compose the short English results note from published, audited CSV rows."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import csv
import json
from pathlib import Path
import sys

REGIONAL = Path(__file__).resolve().parents[1]
ROOT = REGIONAL.parent
sys.path.insert(0,str(ROOT))
from study.report.render import (Page, canvas, A4, H, L, R, INK, TEAL, RUST, SUB,
                                 PALE, LINE, LIGHT, WHITE, HexColor, width, SOURCES)
from pypdf import PdfReader

BLUE = '#386798'
SAND = '#AF5C1B'
SPAN = R-L
MAPS = REGIONAL/'maps'
OBS = REGIONAL/'results/sensing'
SHOW = REGIONAL/'show/evidence'
CLOCK = REGIONAL/'show/cadence/evidence/repeat'
TEST = REGIONAL/'results/test'
PDF = ROOT/'output/pdf/Tidal-Regional-Results.pdf'
SOURCES['Pressure'] = 'https://arxiv.org/abs/1309.6484'


def rows(path):
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def qty(data,key):
    return sum(int(r[key]) for r in data)


def one(data, **tags):
    item, = [r for r in data if all(r[k]==str(value) for k,value in tags.items())]
    return item


def decimal(num,n=1):
    return f'{float(num):,.{n}f}'


class Sheet(Page):
    def chartline(self,pts,color=TEAL,size=1.4):
        if not pts:
            return
        self.pdf.setLineWidth(size)
        self.pdf.setStrokeColor(HexColor(color))
        path = self.pdf.beginPath()
        for i,(x,y) in enumerate(pts):
            if not (L-.1<=x<=R+.1 and 110<=y<=776):
                raise ValueError('chart bounds')
            (path.moveTo if i==0 else path.lineTo)(x,H-y)
        self.pdf.drawPath(path,stroke=1,fill=0)

    def dot(self,x,y,r,color=TEAL):
        self.pdf.setFillColor(HexColor(color))
        self.pdf.circle(x,H-y,r,stroke=0,fill=1)

    def bottom(self,source):
        self.text(L,774,source,8.9,'Mono',SUB,limit=SPAN)
        self.line(L,788,R,788,INK,.86)
        self.text(L,808,self.pdf.stamp,9.1,'Mono',SUB)
        self.text((L+R)/2,808,'Reversible lanes    /    Simulation results',9.4,'Sans',SUB,'center')
        self.text(R,808,f'{self.number:02}   /   {self.pdf.study_pages:02}',9.4,'Mono',INK,'right')
        self.pdf.showPage()


def street_map(page,city,x,y,w,h):
    # Use one scale for all five maps. Centre each crop on a local concentration
    # of links with the most near-stopped readings. No control input uses this crop.
    pts = {r['node']:(float(r['x']),float(r['z'])) for r in rows(REGIONAL/'data'/city/'nodes.csv')}
    seg = rows(REGIONAL/'data'/city/'segments.csv')
    hot = {r['segment'] for r in rows(MAPS/city/'bottlenecks.csv')[:10] if int(r['near_stop_records'])}
    scale=w/1850
    active=[tuple((u+v)/2 for u,v in zip(pts[r['a']],pts[r['b']])) for r in seg if r['segment'] in hot]
    def score(center):
        return sum(max(0,1-((a-center[0])/910)**2-((b-center[1])/680)**2) for a,b in active)
    cx,cz=max(pts.values(),key=score)
    ox,oy=x+w/2-scale*cx,y+h/2+scale*cz
    page.rect(x,y,w,h,LIGHT)
    page.pdf.saveState()
    clip=page.pdf.beginPath()
    clip.rect(x,H-y-h,w,h)
    page.pdf.clipPath(clip,stroke=0,fill=0)
    for r in sorted(seg,key=lambda r:r['segment'] in hot):
        u,v=pts[r['a']],pts[r['b']]
        strong=r['segment'] in hot
        page.line(ox+scale*u[0],oy-scale*u[1],ox+scale*v[0],oy-scale*v[1],
                  RUST if strong else '#607C85',1.37 if strong else .35)
    page.pdf.restoreState()



def game_images(page,source,x,y,w,h,cx=.5,cy=.47,zoom=1):
    from reportlab.lib.utils import ImageReader
    photo = ImageReader(str(source))
    iw,ih=photo.getSize()
    s=max(w/iw,h/ih)*zoom
    page.pdf.saveState()
    box=page.pdf.beginPath()
    box.rect(x,H-y-h,w,h)
    page.pdf.clipPath(box,fill=0,stroke=0)
    page.pdf.drawImage(photo,x+w/2-iw*s*cx,H-y-h/2-ih*s*(1-cy),width=iw*s,height=ih*s)
    page.pdf.restoreState()


def trip_path(row):
    return CLOCK/row['session']/f"run-{int(row['round']):02d}-{row['profile']}"


def fact_data():
    return [r for r in rows(CLOCK/'rounds.csv') if r['role']=='factorial']


def pair_cases():
    return [one(fact_data(),profile=k,device='Spine',control='Pair')
            for k in ('Morning','Evening','Balanced')]


def queue_plot(p,r,top):
    from demo.verify import event_counts
    root=trip_path(r)
    trips=rows(root/'trips.csv')
    total=int(rows(root/'result.csv')[0]['last_frame'])
    ceiling=max(int(r['fixed_peak']),int(r['tidal_peak']))
    cap=10*((ceiling+9)//10)
    x=lambda t:L+27+(SPAN-33)*t/total
    y=lambda n:top+104-82*n/cap
    change,ret=rows(root/'changes.csv')
    opened,back=int(change['opened']),int(ret['closed'])
    p.rect(x(opened),top+21,x(back)-x(opened),83,PALE)
    p.text((x(opened)+x(back))/2,top+12,'Third inbound lane open',9.4,'Med',TEAL,'center')
    for n in (0,cap//2,cap):
        p.text(L+17,y(n)+3,n,9,'Mono',SUB,'right')
        p.line(x(0),y(n),x(total),y(n),LINE,.48)
    for arm,col in (('fixed',BLUE),('tidal',TEAL)):
        stream = [{k:int(t[k]) for k in ('request','admit')} for t in trips if t['policy']==arm]
        q = [a-b for a,b in zip(event_counts(stream,'request',total),event_counts(stream,'admit',total))]
        if max(q)!=int(r[arm+'_peak']):
            raise ValueError('queue peak')
        path=[(x(0),y(0))]
        for t in range(1,len(q)):
            if q[t]!=q[t-1] or t==total:
                path.extend([(x(t),y(q[t-1])), (x(t),y(q[t]))])
        p.chartline(path,col,1.2)
    for t in range(0,total+1,1024):
        p.text(x(t),top+119,t,8.9,'Mono',SUB,'center')
    p.text(L,top+141,'Game frame',9.4,'Med',SUB)
    for x0,col,label in ((R-197,BLUE,'Fixed 2+2'),(R-97,TEAL,'Reversible')):
        p.line(x0,top+137,x0+18,top+137,col,2)
        p.text(x0+24,top+141,label,9.7,'Med',col)


def game_page(pdf,num):
    p=Sheet(pdf,num,'Cities: Skylines    /    Version 2.1.1 repeat','A shorter wait at the entrance')
    am,pm,flat=pair_cases()
    p.paragraph(124,'One reversible lane cut request-to-finish time on a short, isolated test road. The game ran the same vehicle requests on two roads at once. One kept two lanes in each direction.',lines=2)
    game_images(p,SHOW/'wheel.png',L,161,SPAN,131,.5,.474,1.10)
    p.text(L,308,'Version 2.0 recording    /    The end drive moves while the lane is closed. Tables use 2.1.1.',9.35,'Med',SUB)
    p.title(340,'Two local counting stations and one articulated barrier')
    data=[]
    for r,d in zip((am,pm,flat),('AM peak','PM peak','Balanced')):
        data.append([d,r['trips_per_arm'],decimal(r['fixed_mean']),decimal(r['tidal_mean']),
                     decimal(r['gain_pct'],2)+'%',r['borrowed']])
    p.grid(353,['Demand','Trips per road','Fixed','Reversible','Time saved','Lane uses'],
           [92,97,74,88,85,SPAN-436],data,rh=22,hi=(4,),sz=10.8)
    p.paragraph(466,'Means are in game frames per trip and include the entry queue. Lane uses count trips in the new direction. Balanced demand caused no reversal. Small timing differences persisted.',size=10.7,leading=15)
    p.title(515,'How many vehicles were waiting to enter?')
    p.text(R,515,'AM peak',10,'Med',TEAL,'right')
    queue_plot(p,am,530)
    field=one(rows(CLOCK/'factorial.csv'),device='Spine',control='Pair')
    p.paragraph(702,f"Across both peaks, entry delay fell by {-float(field['entry_delta']):.1f} frames per trip. Travel after entry changed by {float(field['road_delta']):+.1f} frames. Synthetic requests and controlled admissions make these results specific to this test road.",size=11,lines=3)
    p.bottom('regional/show/cadence/evidence/repeat/rounds.csv  +  factorial.csv     /     v2.1.1')


def mechanism_page(pdf,num):
    p=Sheet(pdf,num,'Game trial    /    Mechanism and control','When can the lane reopen?')
    am,pm,flat=pair_cases()
    control=rows(CLOCK/'factorial.csv')
    one_gate=rows(trip_path(am)/'changes.csv')[0]
    close,empty,flip,opened=[int(one_gate[k]) for k in ('closed','empty','inverted','opened')]
    p.paragraph(124,'Two stations must agree to lend a lane. They report every 128 frames. Speed now uses a full 16-frame position update. The old one-frame estimate often read zero. Vehicle and reservation checks establish clearance separately.',lines=3)
    p.title(179,'First AM transfer')
    p.text(R,179,'Game frames from closure to opening',9.6,'Med',SUB,'right')
    x=lambda f:L+(SPAN)*(f-close)/(opened-close)
    for lo,hi,c,description in ((close,empty,SUB,'Drain'),(empty,flip,TEAL,'Move'),(flip,opened,BLUE,'Verify')):
        p.rect(x(lo),201,x(hi)-x(lo)-.85,29,c)
        p.text((x(lo)+x(hi))/2,220,f'{description}  {hi-lo}',10.5,'Med',WHITE,'center',x(hi)-x(lo)-3)
    for i,t in enumerate((close,empty,flip,opened)):
        align='left' if not i else 'right' if i==3 else 'center'
        p.text(x(t),247,t,9.1,'Mono',SUB,align)
        p.text(x(t),262,['Close','Clear','Reverse','Open'][i],9.5,'Med',INK,align)
    game_images(p,SHOW/'curve.png',L,278,SPAN,115,.5,.51,1.11)
    p.paragraph(414,'Two end drives move 68 hinged, two-metre sections across a five-metre lane. The same three road segments then reverse in place. A second check precedes opening. The model tests motion and clearance only. Drive forces and crash resistance remain untested.',size=10.6,leading=14.5,lines=4)
    p.title(483,'Does the choice of controller change the result?')
    data=[]
    for r in sorted(control,key=lambda x:(x['control']!='Pair',x['device']!='Spine')):
        name='Two stations' if r['control']=='Pair' else 'Entry counts'
        mech='Articulated' if r['device']=='Spine' else 'Truck'
        data.append([name,mech,r['motion_frames'],decimal(r['mean_closed'],1),
                     decimal(r['gain_pct'],2)+'%',f"{-float(r['reverse_pct']):+.2f}%"])
    p.grid(496,['Control','Barrier','Move','Closed','Saved','Opp. saved'],[116,94,65,74,78,SPAN-427],
           data,rh=23,hi=(4,),shade=0,sz=10.7)
    p.paragraph(637,'Each row covers both peaks. Entry control sees waiting requests. Local control with the articulated barrier saved 29.72% in 2.0 and 27.21% in 2.1. A separate 2.1 run switched twice more on an old vote. Version 2.1.1 requires a fresh vote after reopening. Game timings can also vary.',size=10.7,leading=15,lines=4)
    lost=one(rows(SHOW/'rounds.csv'),role='outage')
    p.paragraph(706,f"The original 2.0 test removed {lost['missing_scans']} clearance readings. Motion waited for two fresh empty samples. The same mechanism is pictured above. In the 2.1.1 repeat, all four balanced trials kept the divider in place.",size=10.7,leading=15,lines=3)
    p.bottom('regional/show/cadence/evidence/comparison.json  +  show/evidence (outage)')

def observations(pdf,num):
    p=Sheet(pdf,num,'Read-only game data    /    Five scenarios','How much can two counts tell us?')
    cities=rows(MAPS/'cities.csv')
    errors=rows(MAPS/'errors.csv')
    samples=qty(cities,'active_observations')
    totals=qty(cities,'monitored_vehicles')
    p.paragraph(123,f'The observer logged {samples:,} vehicle readings across {totals:,} observed vehicles. It sampled each city for 8,192 frames. Each crop is 1.85 km wide. Orange marks links in the top ten for near-stop counts.',lines=3)
    w=(SPAN-16)/5
    for i,(city,label) in enumerate(zip(cities,['Fix the Traffic','Ferry Empire','City of Gardens','Clean Up Crew','By The Dam'])):
        x=L+i*(w+4)
        street_map(p,city['city'],x,158,w,76)
        p.text(x+w/2,248,label,9.15,'Med',INK,'center',w)
    p.title(280,'The compressed road graph')
    p.text(R,280,'Travel error in game frames',9.4,'Sans',SUB,'right')
    values=[]
    for r in cities:
        fmt=lambda key:f'{int(r[key]):,}'
        mae=one(errors,city=r['city'],test='mean_travel_error')
        values.append([r['scenario'],fmt('directed_cells'),fmt('edges'),fmt('lanes'),fmt('signal_nodes'),decimal(mae['error'])])
    p.grid(292,['Scenario','Cells','Edges','Car lanes','Signals','Time MAE'],[130,64,64,81,71,SPAN-410],
           values,rh=22,sz=10.7)
    count=qty([r for r in errors if r['test']=='ordinary_reachability'],'n')
    if any(float(r['error']) for r in errors if r['comparison'] in ('exact','reconstruction')):
        raise ValueError('Graph checks differ')
    p.paragraph(451,f"All {qty(cities,'lanes'):,} lanes retained their mapping. All {count:,} entrance pairs matched under each of two routing rules. Travel time was exact for {qty(cities,'complete_spans'):,} reconstructed passages. Predicting later trips from earlier ones still gave the mean absolute errors (MAE) above.",size=10.9,leading=15.4,lines=4)
    p.title(523,'Stock estimates need side flows and periodic correction')
    obs=rows(OBS/'native.csv')
    pick=lambda rule:one(obs,city='all',rule=rule,kind='junction',miss_pct=0)
    for j,(method,caption) in enumerate([('inlet','Predict exits from entries'),('ends','Integrate both ends'),
                                            ('junction','Include side roads'),('junction_anchor','Add occupancy checks')]):
        error=float(pick(method)['stock_mae'])
        y=549+j*22
        p.text(L,y,caption,10.7,'Med')
        p.rect(L+164,y-8,259,7,LIGHT)
        p.rect(L+164,y-8,259*error/12,7,TEAL if j==3 else BLUE)
        p.text(R,y,decimal(error,2)+' vehicles',10.4,'Med',TEAL if j==3 else SUB,'right')
    sample=pick('junction_anchor')
    p.paragraph(641,f"On {int(sample['sections']):,} junction sections, change in stock equals entries minus exits, including side roads. Missed events and unknown starting counts accumulate. Zero flow can also mean a blocked exit.",size=10.8,lines=3)
    places=rows(OBS/'placements.csv')
    topo,random=[one(places,city='all',method='fifth_'+s) for s in ('topo','random')]
    p.paragraph(704,f"On {topo['chains']} long chains, {int(topo['sites']):,} of {int(topo['cells']):,} sites ({float(topo['ratio'])*100:.1f}%) gave {decimal(topo['stock_mae'],2)} vehicles of stock MAE with topology-based placement and {decimal(random['stock_mae'],2)} with random placement over {random['seeds']} seeds. These sites report counts without images.",size=10.8,lines=3)
    p.bottom('regional/maps/cities.csv  +  errors.csv     /     regional/results/sensing/placements.csv')


def tested(data,method,area='transfer',scene='all'):
    return one(data,group=area,scenario=scene,policy=method)


def pc(row,key='pooled_saved_pct',digits=2):
    return decimal(float(row[key]) or 0,digits)+'%'


def transfer_page(pdf,num):
    p=Sheet(pdf,num,'Offline model    /    Transfer tests','Do two stations still help?')
    tests=rows(TEST/'overview.csv')
    q=tested(tests,'topo2')
    p.paragraph(123,f"Four cities were held out for intervention tests. Each used 10 scenarios and 12 fresh seeds. The model replayed observed route fragments with added traffic, for {int(q['requests']):,} requests per policy. Each policy faced the same demand, events and lane closure rules.",size=11.2,leading=15.7,lines=3)
    p.title(191,'Total time saved against fixed lanes')
    p.text(R,191,'Includes all modelled traffic',9.4,'Med',SUB,'right')
    labels={'ferry':'Ferry Empire','garden':'City of Gardens','crew':'Clean Up Crew','dam':'By The Dam','transfer':'Four cities'}
    values=[]
    for city,name in labels.items():
        values.append([name]+[pc(tested(tests,m,city)) for m in ('clock','rand2','topo2','topo3','dense')])
    p.grid(204,['Map','Timer','Random 2','Targeted 2','Targeted 3','All sites'],
           [116,66,84,86,85,SPAN-437],values,rh=23,hi=(3,),shade=4,sz=10.2)
    p.paragraph(369,f"Targeted sites follow the road network. With two stations, the 95% bootstrap interval for total savings was {pc(q,'lo')} to {pc(q,'hi')}. We resampled the 12 seeds in blocks. The interval describes these maps and demand patterns only.",size=10.7,leading=15,lines=3)
    p.title(433,'What changes with the observation budget?')
    data=[]
    for m,name in [('topo1','One station'),('rand2','Random pair'),('topo2','Targeted pair'),
                   ('topo3','Targeted three'),('dense','All sites'),('clock','Timer')]:
        a=tested(tests,m)
        data.append([name,pc(a),pc(a,'agreement',1),pc(a,'loan_recall',1),
                     a['opposite_harms'],a['branch_harms']])
    p.grid(448,['Rule','Saved','Agree','Loan recall','Opp. P95','Side P95'],
           [116,73,69,91,83,SPAN-432],data,rh=22,hi=(1,),shade=2,sz=10.5)
    p.paragraph(632,'Agreement compares decisions with a full-site rule on the same traffic state. Loan recall counts how often a proposed loan was matched. The last two columns count cases where the 95th percentile of trip time rose by more than 10% for the opposite or side approach.',size=10.7,leading=15,lines=4)
    dense=tested(tests,'dense')
    share=(pc(q,'reference_share_pct',1) if q['reference_share_pct'] else 'undefined')
    p.paragraph(706,f"The pair used two of eight or nine reporting sites. Its savings were {share} of the full-site reference. This test uses traffic counters. It cannot establish a 20% camera budget or a 90% benefit guarantee.",size=10.7,leading=15,lines=3)
    p.bottom('regional/results/test/overview.csv  +  paired.csv     /     regional/control/frozen.json')


def stress_page(pdf,num):
    p=Sheet(pdf,num,'Stress tests    /    Independent checks','Where does the gain break down?')
    tests=rows(TEST/'effects.csv')
    q=tested(tests,'topo2')
    p.paragraph(124,f"The two-station rule improved {q['improve']} cases, tied in {q['tie']} and was slower in {q['worse']}. The worst case cost {decimal(-float(q['worst']),2)}% more. Pooled results weight each case by its fixed-road time. Giving every case equal weight yields {pc(q,'case_mean')}.",size=11.1,lines=3)
    scenarios=['balanced','commute','evening','festival','egress','incident','works','rain','signal','compound']
    names=['Balanced','AM commute','PM commute','Festival','Event exit','Incident','Roadworks','Rain','Signal fault','Combined shock']
    labels=[]
    for scenario,name in zip(scenarios,names):
        value=tested(tests,'topo2','transfer',scenario)
        labels.append([name,pc(value),value['worse'],value['opposite_harms'],
                       value['branch_harms'],f"{int(value['b_delta']):+,d}"])
    p.grid(184,['48 cases each','Saved','Slower','Opp. P95','Side P95','Exit gain'],
           [128,75,65,78,76,SPAN-422],labels,rh=18.8,sz=10.1)
    p.paragraph(420,'Slower counts cases with higher total time. P95 columns count large tail delays as on the previous page. Exit gain counts extra exits by peak end in the busy direction. Inbound totals include merging traffic.',size=10.5,leading=14.9,lines=3)
    p.paragraph(472,f"The rule raised a new warning during {q['alarms_detected']} of {q['shock_cases']} disturbances. Median delay among detections was {decimal(q['median_lag'],0)} seconds. A queue can persist beyond the disturbance. A warning alone cannot distinguish a red light from an incident.",size=10.7,leading=15,lines=3)
    p.title(541,'Independent SUMO check')
    p.text(R,541,'12 seeds per scene',9.3,'Med',SUB,'right')
    micro=rows(TEST/'sumo-summary.csv')
    values=[]
    for scene,title in [('peak','Peak'),('side','Busy side road'),('balanced','Balanced'),('limited','Slow exit')]:
        select=lambda rule:one(micro,policy=rule,scene=scene)
        r=select('exit')
        values.append([title,f"{int(r['trips']):,}",decimal(r['fixed_mean']),pc(select('two'),'saving'),
                       pc(r,'saving'),r['changes']])
    p.grid(554,['Scene','Trips','Fixed, s','Two sites','Add exit','Changes'],
           [117,69,79,79,77,SPAN-421],values,rh=19.8,sz=10.25)
    p.paragraph(681,'The connected junction uses vehicle-level simulation and permits a west-side loan only. Add exit includes a speed sensor downstream. Changes count lane openings with that extra site. This test has its own timing and checks for collisions and teleports.',size=10.5,leading=15,lines=4)
    p.text(L,748,'Methods',9.6,'Med',SUB)
    pos=L+48
    for label,key in [('TM:PE routing','TM:PE'),('Pressure control','Pressure'),('SUMO lane reversal','SUMO'),('TripInfo','TripInfo')]:
        pos=p.link(pos,748,label,key)+18
    p.bottom('regional/results/test/effects.csv  +  sumo-summary.csv     /     regional/design.md')


def fairness_page(pdf,num):
    p=Sheet(pdf,num,'Opposing traffic    /    New demand','Who pays for the faster lane?')
    ext=REGIONAL/'protection'
    results=rows(ext/'confirm/overview.csv')
    def get(mode,sites='topo2',key='all'):
        return one(results,mode=mode,policy=sites,group=key)
    a,b,c=[get(k) for k in ('original','reserve','early')]
    p.paragraph(123,f"The first test exposed long delays in the direction giving up a lane. We then tested two stricter rules on five previously seen maps. Each used {int(a['n']):,} trips across {a['cases']} new cases. Each row uses its own matched fixed lanes.",size=11.2,lines=3)
    p.title(190,'Two observation sites')
    p.text(R,190,'Compared with fixed 2+2',9.4,'Med',SUB,'right')
    values=[]
    for label,q in [('Original pair',a),('Reserve',b),('Early veto',c)]:
        values.append([label,pc(q,'saved_pct'),'+'+pc(q,'donor_mean_cost_pct'),
                       q['donor_over10'],q['donor_over50'],q['losses']])
    p.grid(203,['Rule','Time saved','Opp. cost','Over 10%','Over 50%','Slower'],
           [112,88,81,82,82,SPAN-445],values,rh=23,hi=(1,),shade=1,sz=10.35)
    p.paragraph(320,'Opp. cost is the change in mean trip time on the opposite approach. The next two columns count cases where its 95th percentile rose above each threshold. Slower counts cases where total trip time increased.',size=10.6,leading=15,lines=3)
    p.title(388,'How the reserve works')
    p.paragraph(412,'Both zones report flow, stopped traffic and confidence. The reserve stops a new loan if the estimated opposite flow exceeds 0.18 vehicles per second. The early veto uses 0.13. High stopped density or uncertain readings can veto both. The rule cannot authorize a new lane by itself.',size=10.7,leading=15,lines=4)
    p.title(488,'When does a reserve help?')
    p.text(R,488,'Time saved in 60 cases per row',9.4,'Med',SUB,'right')
    effects=[]
    for key,title in [('commute','AM commute'),('evening','PM commute'),('festival','Festival'),
                      ('signal','Signal fault'),('works','Roadworks'),('compound','Combined shock')]:
        q=[get(method,key='event_'+key) for method in ('original','reserve','early')]
        effects.append([title]+[pc(v,'saved_pct') for v in q]+[q[1]['donor_over10']])
    p.grid(501,['Demand','Original','Reserve','Early veto','Reserve over 10%'],
           [128,79,78,89,SPAN-374],effects,rh=19.6,hi=(2,),sz=10.2)
    p.paragraph(664,f"The reserve cut large opposite delays from {a['donor_over10']} cases to {b['donor_over10']}. It also gave up {decimal(float(a['saved_pct'])-float(b['saved_pct']),2)} percentage points of time savings. Opposite P95 still rose by up to {pc(b,'worst_pct')}. No rule guaranteed a limit on delay.",size=10.9,leading=15.3,lines=3)
    p.paragraph(728,f"Fresh seeds 8101–8112 followed a pilot on 3101–3104. The reserve saved {pc(b,'saved_pct')} with a 95% seed bootstrap interval of {pc(b,'lo')} to {pc(b,'hi')}. These extra vetoes are experimental.",size=9.8,leading=13.3,lines=3)
    p.bottom('regional/protection/selection.json    /    confirm/overview.csv    +    confirm/paired.csv')


def compose(pages, target=PDF):
    target.parent.mkdir(parents=True,exist_ok=True)
    pdf=canvas.Canvas(str(target),pagesize=A4,pageCompression=1,invariant=1)
    pdf.study_pages=len(pages)
    pdf.stamp=datetime.now(timezone(timedelta(hours=8))).strftime('%d %b %Y').upper()
    pdf.setTitle('Tidal 2.1.1 | Reversible lanes with limited observations')
    pdf.setSubject('Native simulator, matched demand and out-of-map validation')
    pdf.setAuthor('Tidal')
    for number,fn in enumerate(pages,1):
        fn(pdf,number)
    pdf.save()
    doc=PdfReader(str(target))
    if len(doc.pages)!=len(pages):
        raise ValueError('page count')
    for i,p in enumerate(doc.pages,1):
        msg=p.extract_text()
        if any(k in msg for k in ('\ufffd','None','PLACEHOLDER','NaN','\x00')) or len(msg)<300:
            raise ValueError(f'Invalid text on page {i}')
        print(i,len(msg),msg.splitlines()[3])


if __name__=='__main__':
    compose([game_page,mechanism_page,observations,transfer_page,stress_page,fairness_page])
