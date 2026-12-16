"""Build the English brief directly from the audited game and camera ledgers."""
import argparse
from hashlib import sha256
from layout import *
from sensors import sensor_page
from passages import crossing_page
from placement import placement_page
from divider import divider_page
from infrastructure import fixture_page
from decision import decision_page
from diagnostic import diagnostic_page
from incident import incident_page

def number(value):
    return f'{int(value):,}'

def native_still(clip,frame):
    folder=RUN/clip
    evidence=load(E/'view'/clip/'view.json')
    file=folder/f'view-{frame}.png'
    reference=next(r for r in evidence['stills'] if r['name']==file.name)
    require(sha256(file.read_bytes()).hexdigest()==reference['sha'],'Native still changed')
    return file

def mechanism(p,run,clip):
    base=E/'street'/run
    proof=load(base/'verification.json')
    audit=load(base/'audit.json')
    guard=proof['guard']
    strip=table(base/'strip.csv')
    during=proof['vehicles']['borrowed']
    early=proof['vehicles']['original']
    after=proof['vehicles']['restored']
    count=proof['opposing_overlap_pair_samples']
    req,opened,restored,span=[guard[k] for k in ('request','opened','restored','frames')]
    end=opened+guard['hold']
    length=sum(float(r['length']) for r in strip)
    users=[r for r in table(base/'vehicles.csv') if r['phase']=='borrowed' and r['linked']=='1']
    require(len(users)==during['linked'] and audit['end']==span,'Wrong sample')
    require(all(m['route_verified'] for m in proof['network']),'Probe evidence')
    comparison=load(E/'view'/'current.json')
    pair=E/'street'/(run+'-'+comparison['control'])
    whole,=[r for r in table(pair/'differences.csv') if r['phase']=='all' and r['zone']=='city']
    rise=float(whole['difference_pp'])
    require(rise>0,'Reassess the headline')
    p.title(1,'Fix the Traffic    /    Mechanism',
        'The lane reversed. The near-stop share rose.',
        f"One scripted 2+2 to 3+1 cycle. Citywide near-stops rose from {float(whole['control_pct']):.3f}% to {float(whole['trial_pct']):.3f}% of samples (+{rise:.3f} percentage points).")
    picture=native_still(clip,5)
    caption='Study road in the full-run comparison. Red means a larger near-stop share.'
    p.image(37,133,414,picture)
    p.text(37,382,caption,9.6,REG,MUTED,limit=416)
    p.section(478,146,'What the game recorded')
    p.metric(478,181,f'{length:.0f} m','Lane length')
    p.metric(633,181,number(audit['segments']),'City road segments')
    p.metric(478,236,number(len(users)),'End-to-end crossings',TEAL)
    p.metric(633,236,number(count),'Opposing overlaps*',TEAL if count==0 else WARM)
    p.rule(478,271,327)
    wait,=[v for v in table(E/'street'/'wait_causes.csv') if v['run']==run]
    require(int(wait['delta'])==opened-req and int(wait['scans'])*32==opened-req,'Scan clock')
    p.para(478,290,f"Old paths blocked an empty lane in {wait['path_only']} of {wait['scans']} checks. Of {wait['owner_polls_with_routes']} polls with bookings, {wait['multiple_units_one_vehicle']} traced multiple path units to just one vehicle. After restoration, {after['moving']} vehicles moved in the original direction.",
           324,11.1,15.0,INK,5)
    cycle,=[v for v in table(E/'street'/'exchange_times.csv') if v['run']==run]
    require(int(cycle['withdraw'])==req and int(cycle['ask'])==guard['scheduled'],'Opening schedule')
    require(int(cycle['accepting'])+int(cycle['drain'])+int(cycle['total_closed'])==int(cycle['cycle'])==restored-req,'Closure clock')
    p.text(478,350,'One pair. No evidence of citywide time savings.',11.2,BOLD,INK,limit=324)
    p.text(478,376,f"Open to new routes for {float(cycle['accepting_pct']):.1f}% of the cycle",12.9,BOLD,WARM,limit=325)
    p.section(37,412,'Lane state by simulation tick')
    p.text(805,412,f'{run}   /   {number(span)} ticks',10,NUM,MUTED,'right')
    boundaries=[0,req,opened,proof['search_gate']['requested'],end,restored,span]
    colours=[INK,'#A35E31',TEAL,'#266B81','#A35E31',INK]
    for a,b,heading,c in zip(boundaries,boundaries[1:],['2+2','Clearing','3+1 open','Drain','Clearing','2+2'],colours):
        x=37+768*a/span
        width=768*(b-a)/span
        require(width>0,'Negative display period')
        p.box(x,425,width-.4,22,c)
        if width>fonts.stringWidth(heading,BOLD,10.2)+9:
            p.text(x+width/2,440,heading,10.2,BOLD,PAPER,'center')
    text=f'Request {number(guard["scheduled"])}   /   Close {number(req)}   /   Open {number(opened)}   /   Block bookings {number(proof["search_gate"]["requested"])}   /   Close {number(end)}   /   Restore {number(restored)}'
    p.text(37,465,text,10.2,NUM,MUTED,limit=766)
    p.para(37,493,f"* Overlaps count opposing body rectangles per pair and tick during the transfers and loan. The check covers observed vehicles only. The guard blocked switching for {guard['missing_signal_ticks']} ticks without clearance data. The divider stayed fixed. We did not track parking changes. The cycle runs from first closure to restoration.",
           761,11.1,16,INK,3)
    p.end(f'Source   /   street/{run}/verification.json, actions.csv, vehicles.csv and street/wait_causes.csv   |     Cities: Skylines {audit["game_version"]}')

def traffic(p,trial,control,clip):
    data=E/'street'/(trial+'-'+control)
    conditions=load(data/'conditions.json')
    require(conditions['action']==trial and conditions['control']==control and conditions['scope']=='descriptive','Wrong arms')
    rows={(r['phase'],r['zone']):r for r in table(data/'differences.csv')}
    raw=table(data/'samples.csv')
    g=load(E/'street'/trial/'guard.json')
    span=g['frames']
    require({int(r['hi']) for r in raw if r['phase']=='all'}=={span},'Incomplete pair')
    aa=load(E/'aa/summary.json')
    off_a,off_b=[aa[n]['stopped_pct'] for n in ('quietB','quietC')]
    pair=load(E/'view'/clip/'view.json')
    was_pilot=trial=='long04'
    label='Natural-weather pilot' if was_pilot else 'Dry follow-up'
    p.title(2,'Traffic observations','One pair cannot establish a citywide gain',
        f"{label}. All {number(span)} ticks include closure and return. The two runs used the same signal schedule.")
    p.section(37,145,'Share of vehicle samples near a stop')
    p.text(805,145,'Trial minus control    /    percentage points',10.2,REG,MUTED,'right')
    titles=['Zone','Control','Trial','Change','Control samples','Trial samples']
    xs=[48,271,370,469,633,791]
    p.box(37,159,768,25,INK)
    for i,label in enumerate(titles):
        p.text(xs[i],176,label,10.5,BOLD,PAPER,'right' if i else 'left')
    for j,(key,label) in enumerate([('city','All city roads'),('corridor','Study road'),('priority','Added direction'),
                 ('opposite','Opposite direction'),('neighbour_arms','Connecting roads')]):
        y=184+j*26
        if j%2==0:p.box(37,y,768,26,GRAY)
        r=rows['all',key]
        count=[]
        for n,tag in ((control,'control_pct'),(trial,'trial_pct')):
            item,=[a for a in raw if a['run']==n and a['phase']=='all' and a['zone']==key]
            total=int(item['vehicle_samples'])
            require(abs(100*int(item['near_stop_samples'])/total-float(r[tag]))<1e-4,'Incorrect percentage')
            count.append(number(total))
        p.text(xs[0],y+17,label,11, BOLD if j==0 else REG,INK)
        delta=float(r['difference_pp'])
        for i,value in enumerate([f"{float(r['control_pct']):.3f}%",f"{float(r['trial_pct']):.3f}%",
                                   f'{delta:+.3f}',*count],1):
            colour=(TEAL if delta<0 else WARM if delta>0 else INK) if i==3 else INK
            p.text(xs[i],y+17,value,11.3,NUM,colour,'right')
    p.rule(37,314,768)
    p.text(37,331,'A near-stop means engine speed below 0.10. One sample every eight ticks weights waiting time. A trip can contribute many samples.',
           10.3,REG,MUTED,limit=768)
    require(pair['group']=='A/B' and pair['change_cells']==pair['paired_intervals']*pair['links'],'Missing signed map')
    require(pair['anchor']==span and pair.get('overview'),'Missing full-period image')
    p.image(37,349,301,native_still(clip,2))
    p.text(37,534,'Full-run change. Grey indicates insufficient data.',9.3,REG,MUTED,limit=310)
    p.section(358,362,'How to read the map')
    delta,=[r for r in pair['stills'] if r['side']==2 and r['zoom']==0]
    require(delta['fewer']+delta['more']+delta['same']==delta['observed'],'Paired map partition')
    require(abs(delta['city_pp']-float(rows['all','city']['difference_pp']))<.0001 and
            abs(delta['road_pp']-float(rows['all','corridor']['difference_pp']))<.0001,'UI and sample totals disagree')
    p.para(358,384,f"Across the full period, {number(delta['fewer'])} roads had a lower share (green), {number(delta['more'])} had a higher share (red) and {number(delta['same'])} were unchanged at display precision. Only {number(delta['observed'])} of {number(pair['links'])} roads had enough observations in both runs.",
           444,11.1,15.2,INK,4)
    p.section(358,441,'The two runs already differed before closure')
    before=rows['before','city']
    early,loan=(float(rows[k,'opposite']['difference_pp']) for k in ('before','loan'))
    p.para(358,463,f"Before closure the city gap was {float(before['difference_pp']):+.2f} points. The direction losing a lane already had a gap of {early:+.2f} points. It was {loan:+.2f} during the loan. Rain differed and the calendar clocks drifted by up to {number(round(conditions['max_calendar_delta_sec']))} seconds. Two 8,192-tick runs with no intervention recorded {off_a:.2f}% and {off_b:.2f}% citywide.",
           444,11.1,15.2,INK,5)
    p.end(f'Source   /   street/{trial}-{control}/samples.csv and differences.csv     |     aa/summary.json     |     One run per arm')

def build(dest,trial,control,clip,film,extras,examples,samples):
    report=Page(dest)
    current=load(E/'view'/'current.json')
    overview=current['overview']
    screen=load(E/'view'/overview/'view.json')
    require(current['clip']==clip and screen['sources']==[control,trial] and
            screen['overview']==current['overview_sha256'],'Unmatched full map')
    mechanism(report,trial,overview)
    traffic(report,trial,control,overview)
    crossing_page(report,trial,control)
    sensor_page(report,extras)
    placement_page(report)
    divider_page(report,film,examples)
    decision_page(report)
    diagnostic_page(report,samples)
    fixture_page(report,film)
    incident_page(report)
    report.save()

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('trial')
    cli.add_argument('control')
    cli.add_argument('clip')
    cli.add_argument('--film',nargs=2)
    cli.add_argument('--samples',nargs=2,default=['depth01','depth02'])
    cli.add_argument('--examples',nargs='+',default=['rail01','line02'])
    cli.add_argument('--camera',nargs=2,action='append',default=[])
    args=cli.parse_args()
    require(all(x.isalnum() for x in (args.trial,args.control,args.clip)),'Unexpected identifier')
    require(load(E/'street'/args.trial/'verification.json')['mechanism_verified'],'Use a passed trial for the main brief')
    require(load(E/'view'/args.clip/'view.json')['sources']==[args.control,args.trial],'Use the same pair for playback')
    OUT.mkdir(parents=True,exist_ok=True)
    dest=OUT/'Tidal-City-Day1.pdf'
    build(dest,args.trial,args.control,args.clip,args.film,[(n,int(k)) for n,k in args.camera],args.examples,args.samples)
    from pypdf import PdfReader
    pages=PdfReader(dest).pages
    require(len(pages)==PAGE_COUNT and all(len(p.extract_text())>700 for p in pages),'Incomplete text')
    print(dest)
