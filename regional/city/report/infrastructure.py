"""Route the home line around measured lamps. Keep traffic and hardware tests separate."""
from math import cos,pi,sqrt
from layout import *


def figure(p,nearby):
    def point(x,z):return 421+2.52*x,239-110*z
    p.box(37,142,768,151,GRAY)
    p.text(54,162,'HOME POSITION     /     PLAN VIEW',9.7,BOLD,MUTED)
    p.text(784,162,'Lateral offsets exaggerated',10.1,REG,MUTED,'right')
    p.rule(78,239,686,INK)
    p.rule(78,173,686,LINE)
    p.text(70,177,'0.6 m',9.4,NUM,MUTED,'right')
    p.text(70,242,'0',9.4,NUM,MUTED,'right')
    curve=[.30*(1-cos(pi*j/10.5)) for j in range(-68,69)]
    path=[0.]
    for a,b in zip(curve,curve[1:]):path.append(path[-1]+sqrt(4-(a-b)**2))
    axis=path[68]
    p.pdf.setStrokeColor(HexColor(TEAL));p.pdf.setLineWidth(2.15)
    q=p.pdf.beginPath()
    for i,z in enumerate(curve):
        x,y=point(path[i]-axis,z)
        (q.lineTo if i else q.moveTo)(x,H-y)
    p.pdf.drawPath(q,stroke=1,fill=0)
    p.pdf.setFillColor(HexColor(WARM))
    for value in nearby:
        x,y=point(value,0)
        p.pdf.circle(x,H-y,4.25,stroke=0,fill=1)
    for x,v in [(-136,'−136 m'),(0,'Centre'),(136,'+136 m')]:
        p.text(point(x,0)[0],258,v,9.7,NUM,MUTED,'center')
    p.box(81,276,17,2.2,TEAL)
    p.text(106,280,'New home line',10,REG,INK)
    p.box(306,276,17,1.2,INK)
    p.text(331,280,'Former line',10,REG,INK)
    p.pdf.setFillColor(HexColor(WARM))
    p.pdf.circle(531,H-277,3.5,stroke=0,fill=1)
    p.text(542,280,'Six lamp bases within the span',10,REG,INK)


def fixture_page(p,film):
    root=E/'fixtures'
    items=table(root/'fixture01/projections.csv')
    lamps=[r for r in items if r['name']=='Avenue Light' and r['site']=='3']
    centre=sum(float(v[k]) for v,k in [(table(E/'street/railF2/strip.csv')[0],'bx'),
        (table(E/'street/railF2/strip.csv')[-1],'ax')])/2
    nearby=[float(r['x'])-centre for r in lamps if int(r['home'])]
    require(len(lamps)==8 and len(nearby)==6 and all(abs(k)<136 for k in nearby),'Lamp count')
    basis=load(root/'gate.json')
    checks=sorted((root/'metrology').glob('*/summary.json'))
    valid=[load(q) for q in checks if load(q)['result']]
    require(len(checks)==3 and len(valid)==1 and valid[0]['run']==basis['source'],'Calibration changed')
    size=valid[0]['result']
    failed=load(E/'film/railF1/clock.json')
    require(not failed['passed'] and failed['display_mismatch']==81,'Clock warning')
    p.title(9,'Engineering    /    Fixed objects','The straight divider crossed six lamp bases',
            'Two views of each section located the same lamps. We curved the resting divider around them and kept the road intact.')
    figure(p,nearby)
    n=sum(int(r['boxes']) for r in table(root/'fitting.csv'))
    flat=[r for r in table(root/'home.csv') if r['offset_cm']=='40']
    hits=sum(int(r['contacts']) for r in flat)
    require(len(flat)==4 and hits>0 and not any(int(r['contacts']) for r in table(root/'fitting.csv')),'Fit evidence')
    p.section(37,320,'Why the curve matters')
    p.para(37,342,f"Shifting the straight rail 40 cm caused a vehicle box overlap for {hits} ticks. We replayed the new line against {n:,} vehicle samples with the rail at rest and found no overlap. These four runs helped shape the design.",
           360,11.3,15.8,INK,5)
    p.section(37,438,'Measuring the lamp bases')
    p.para(37,460,f"Two calibration attempts failed. A known-size cube then verified the image scale. We measured {size['rays']} angles at two resolutions. The padded estimate was {size['radius_m']*100:.1f} cm. We used a {basis['radius_m']*100:.0f} cm base radius and a 12 cm divider radius.",
           360,11.1,15.6,INK,5)
    available=sorted((root/'bypass').glob('*/result.json'))
    if available:
        last=load(available[-1])
        gap=last['min_gap_m']
        run=last['trial']
        record=load(E/'street'/run/'account.json')
        require(record['rail_profile']=='bow-v4','Lamp record')
        note=f"The {run} build checked eight bases at 417 planned positions. The smallest horizontal gap was {gap*100:.2f} cm. The first curved trial failed the vehicle test on p. 10. "
        note+=("The main clip shows the curve." if film and film[0]==run else "The main clip shows the straight rail.")
    else:
        gap=min(float(q['gap_m']) for q in table(root/'predictions.csv'))
        note=f"The planned curve leaves {gap*100:.2f} cm between the two envelopes at the closest point. This calculation covers eight lamp bases across 417 poses. The selected clip shows the earlier straight rail."
    p.section(431,320,'Horizontal clearance')
    p.para(431,342,note,370,11.3,15.8,INK,5)
    p.section(431,438,'Unresolved surface constraint')
    profiles=[load(path)['test'] for path in sorted((root/'grade').glob('*/result.json'))]
    good=[v for v in profiles if v['calibrated']]
    rise=set(h['rise_mm'] for v in good for trace in v['profile'].values() for h in trace)
    if len(rise)==1 and None not in rise:
        height,=rise
        require(all(len(q)==2 for v in good for q in v['profile'].values()) and
                all(u['rise_mm']==height for v in good for u in v['direct'].values()),'Height disagreement')
        status=f"After one failed calibration, two image scales and direct road geometry agreed. The centre is {height/1000:.2f} m above the inner lanes. "
    else:status="The central strip remains. We could not verify its height from calibrated surface readings. "
    p.para(431,460,status+"Wheel contact and kerb climbing remain untested. The proposed bend at Site 0 crosses two lamp bases.",
           370,11.1,15.6,WARM,5)
    p.end('Source   /   fixtures/fixture01, metrology, home.csv, fitting.csv, gate.json and grade/grade02    |    Distances in game units')
