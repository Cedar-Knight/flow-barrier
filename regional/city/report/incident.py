"""Position and clearance records of one rejected path, in local metres."""
import sys
from layout import *


def incident_page(p):
    sys.path.insert(0,str(CITY/'checks'))
    import incident_ledger
    folder=E/'street/railF3'
    incident_ledger.verify_incident(folder)
    data=table(folder/'departure_body.csv')
    samples=data[:96:16]
    require(len(samples)==6 and all(len({tuple(s[k] for k in ['x','z','dx','dz','gap'])
                 for s in data[i:i+16]})==1 for i in range(0,96,16)),'Unexpected positions')
    p.title(10,'Exception review   /   railF3','One car crossed the divider and came back',
        'A hatchback kept the same lane assignment for both overlaps. The 136 sections had already stopped moving.')
    p.section(37,145,'Vehicle 15358    /    six recorded positions in order')
    p.section(552,145,'Projected body clearance')
    p.box(37,160,495,222,GRAY)
    scale=15
    def xy(x,z):return 37+(x+74)*scale,375-z*scale
    def line(x1,y1,x2,y2,colour,w,dotted=False):
        c=p.pdf
        c.saveState()
        c.setStrokeColor(HexColor(colour));c.setLineWidth(w)
        if dotted:c.setDash(3,3)
        c.line(x1,H-y1,x2,H-y2)
        c.restoreState()
    points=[]
    for r in samples:
        px,py=xy(float(r['x']),float(r['z']))
        w,h=scale*float(r['dx']),scale*float(r['dz'])
        flag=float(r['gap'])<0
        points.append((px,py,w,h,flag))
        p.box(px-w,py-h,2*w,2*h,'#F8D9C9' if flag else '#D1E4EA')
    band=xy(0,6)[1]
    p.box(37,band-1.8,495,3.6,INK)
    p.text(48,180,'FROM THE CURB SIDE',9.5,BOLD,MUTED)
    p.text(48,302,'Stationary rail',9.4,BOLD,INK)
    p.text(48,368,'BORROWED SIDE',9.5,BOLD,MUTED)
    line(466,364,511,364,INK,1.4)
    for x in (466,511):line(x,361,x,367,INK,1)
    p.text(488.5,357,'3 m',9,NUM,MUTED,'center')
    for a,b in zip(points,points[1:]):
        line(a[0],a[1],b[0],b[1],MUTED,1.1,True)
    for i,(px,py,w,h,flag) in enumerate(points,1):
        colour=WARM if flag else SKY
        c=p.pdf
        c.saveState()
        c.setStrokeColor(HexColor(colour));c.setLineWidth(1.1)
        c.rect(px-w,H-py-h,w*2,h*2,stroke=1,fill=0)
        c.setFillColor(HexColor(colour));c.circle(px,H-py,8.2,fill=1,stroke=0)
        c.restoreState()
        p.text(px,py+3.5,i,10,BOLD,PAPER,'center')
    p.text(37,400,'Boxes are conservative body projections. Dashes connect samples taken 16 ticks apart.',10,REG,MUTED)
    p.text(552,177,'Step',10,BOLD,MUTED)
    p.text(666,177,'First tick',10,BOLD,MUTED,'right')
    p.text(803,177,'Signed gap',10,BOLD,MUTED,'right')
    for i,r in enumerate(samples):
        y=202+i*25
        v=float(r['gap'])
        colour=WARM if v<0 else INK
        p.rule(552,y-17,252)
        p.text(556,y,str(i+1),11,BOLD,colour)
        p.text(666,y,f"{int(r['tick']):,}",11,NUM,colour,'right')
        p.text(803,y,f'{v:+.3f} m',11,NUM,colour,'right')
    p.para(552,356,'Negative gaps mark two 16-tick overlaps. At step 3 the full box was on the borrowed side. Geometry alone cannot establish impact.',249,10.7,14.6,MUTED,4)
    p.rule(37,420,768)
    p.section(37,445,'Why this run failed')
    p.para(37,467,'Both logs agreed at all 16 shared samples. The car approached from the curb, crossed the rail twice, then turned around beyond the site. It later counted as one of five through vehicles on lane 7. The inspection clip first flags it at 46.85 s.',359,10.9,15.2,INK,5)
    second=E/'street/railF4'
    acc=load(second/'cohort.json')['summary']
    refusal=load(second/'cancelled_rail.json')
    match=load(second/'terminal_matches.json')['summary']
    require(not refusal['movement_ticks'] and acc['exposure']==refusal['closed_ticks'] and
            acc['opening']['curb_without_other_lane_veto']==match['sole_scans'],'Unexpected refusal')
    p.section(431,445,'Follow-up   /   railF4 cancelled the request')
    p.para(431,467,f"The lane closed for {acc['exposure']:,} ticks and never reversed. Curb arrivals alone blocked {match['sole_scans']:,} of {acc['opening']['polls']:,} checks. A police car still overlapped the resting rail for {refusal['body']['contacts']} ticks. The filter rejected {acc['departure_steps']:,} departure search steps. One trip can trigger many searches.",370,10.9,15.2,INK,5)
    p.end('Source   /   street/railF3/departure_body.csv, departure_samples.csv    /    street/access.md    /    railF4/cohort.json')
