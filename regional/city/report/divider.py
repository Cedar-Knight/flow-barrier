"""A separate movement and clearance page. No transfer of safety or traffic credit."""
from hashlib import sha256
from layout import *

def audit_case(name):
    require(name.isalnum(),'Bad experiment name')
    base=E/'street'/name
    proof=load(base/'verification.json')
    rail=proof['rail']
    body=rail['body']
    geometry=rail['geometry']
    steps=[r for r in table(base/'motion.csv') if int(r['after'])!=int(r['before'])]
    require(len(steps)==rail['movement']['on_ticks']==2*geometry['step_count']==832,'Missing step')
    require(all(r['signal']=='1' and int(r['unknown'])==0 and int(r['contacts'])==0 for r in steps),
            'Unsafe advancement')
    require(rail['unknown_ticks']==0 and body['contact_while_advancing']==0 and
            proof['guard']['restored']>proof['guard']['opened']>0,'Incomplete exchange')
    count=body['vehicles_flagged']
    if body['contacts']:
        alarms=table(base/'rail_contacts.csv')
        require(sum(int(r['samples']) for r in alarms)==body['contacts'] and
                len(set(int(r['id']) for r in alarms))==count,'Episodes differ from audit')
    accepted=proof['mechanism_verified']
    require(not accepted or (rail['verified'] and proof['vehicles']['borrowed']['linked'] and
            proof['opposing_overlap_pair_samples']==body['contacts']==0),'Cannot pass with contact')
    return dict(run=name,width=geometry['shift_m'],proof=proof,geometry=geometry,steps=steps,
                through=proof['vehicles']['borrowed']['linked'],original=proof['vehicles']['restored']['linked'],
                pairs=proof['opposing_overlap_pair_samples'],flags=count,contacts=body['contacts'],
                accepted=accepted,side='West' if int(table(base/'strip.csv')[0]['slot'])==6 else 'East')

def stock_counts():
    old=E/'street'/'line01'
    withdrawal,=[int(r['tick']) for r in table(old/'actions.csv') if r['action']=='WITHDRAW']
    curb={int(r['tick']):r for r in table(old/'curb.csv')}
    before=int(curb[withdrawal]['present'])
    require(before and int(curb[withdrawal+32]['removed'])==before and int(curb[withdrawal+32]['present'])==0,
            'Curb census changed')
    census=E/'street'/'line02'
    slots=table(census/'parked_changes.csv')
    total=load(census/'parking.json')
    require(total['verified'] and len(slots)==12 and all(int(r['lost'])==int(r['moved_10cm'])==0 for r in slots)
            and sum(int(r['initial']) for r in slots if r['offset']=='1')==total['baseline_observations'],
            'Lane update census changed')
    return before,total['baseline_observations']

def still(p,case,frame):
    name=case['run']
    folder=E/'film'/name
    meta=load(folder/'film.json')
    sample=load(folder/f'move-{frame}.json')
    source=folder/f'move-{frame}.png'
    witness=sample['selected']
    require(load(folder/'clock.json')['passed'] and
            sha256((folder/'clock.json').read_bytes()).hexdigest()==meta['rail']['clock'],'Presentation clock')
    require(frame.isdigit() and meta['name']==name==sample['name'] and meta['digest']==sample['source']
            and not meta['partial'] and witness['frame']==frame and int(witness['matched'])>=3 and
            meta['rail']['ledger']==case['proof']['rail']['files']['rail.csv'] and
            sha256(source.read_bytes()).hexdigest()==sample['sha256'],'No matching native image')
    p.image(37,129,334,source)
    direction='return' if int(witness['returning']) else 'deployment'
    p.text(37,333,f"Game frame {frame}   /   {name}   /   {direction}   /   tick {float(witness['tick']):,.1f}",
           9.5,REG,MUTED,limit=334)

def motion_graph(p,c):
    steps=c['steps'][:416]
    start=int(steps[0]['tick'])-1
    end=int(steps[-1]['tick'])
    p.box(37,131,334,179,GRAY)
    p.section(52,150,c['run']+'   /   first shift')
    p.text(52,171,'416',9,NUM,MUTED)
    p.text(52,270,'0',9,NUM,MUTED)
    p.rule(78,267,277,MUTED)
    p.rule(78,168,277,MUTED)
    x,y=78,267
    for r in steps:
        u=78+277*(int(r['tick'])-start)/(end-start)
        v=267-99*int(r['after'])/416
        p.pdf.setLineWidth(2)
        p.pdf.setStrokeColor(HexColor(WARM if u-x>1.5 else TEAL))
        p.pdf.line(x,H-y,u,H-v)
        x,y=u,v
    p.text(78,287,f'{start:,}',10,NUM,MUTED)
    p.text(217,287,'Simulation tick',10,REG,MUTED,'center')
    p.text(354,287,f'{end:,}',10,NUM,MUTED,'right')
    p.text(37,332,'Orange marks holds. The vertical scale counts completed steps.',10,REG,MUTED,limit=334)

def divider_page(p,film,names):
    require(1<=len(names)<=8 and len(set(names))==len(names),'Choose 1 to 8 distinct examples')
    cases=[audit_case(n) for n in names]
    sample=cases[-1]
    if film:
        require(film[0] in names,'Film must also appear in movement table')
        sample=cases[names.index(film[0])]
    g=sample['geometry']
    headline='The divider completed both shifts' if sample['accepted'] else 'The divider stopped, but a conflict remained'
    sub='Each example is a separate scripted test. The city comparison on pages 1–3 ran without a moving divider.'
    p.title(6,'Engineering    /    Divider clearance',headline,sub)
    if film:still(p,sample,film[1])
    else:motion_graph(p,sample)
    p.section(393,143,f"Motion and clearance   /   {sample['run']}")
    p.para(393,164,f"The {g['span_m']} m chain moved up to {g['shift_m']} m and back. All 832 moving ticks passed the clearance test. The largest length error across {g['links']} simulated links was {g['max_xyz_error_mm']:.3f} mm. Wheel forces were not modelled.",
           411,11,14.5,INK,4)
    if sample['accepted']:
        info=load(E/'street'/sample['run']/'cohort.json')['summary']
        require(info['through']==sample['through'],'Wrong path cohort')
        note=f"Of {sample['through']} through vehicles, {len(info['went_west_outside'])} had already travelled west past the site before using the borrowed lane. Minimum vehicle gap was {sample['proof']['rail']['body']['min_gap_m']*100:.1f} cm. See p. 9 for lamp conflicts."
    else:
        require(sample['contacts']>0,'Review the reason this attempt failed')
        units='vehicle' if sample['flags']==1 else 'vehicles'
        note=f"This run failed. The stationary divider overlapped {sample['flags']} projected {units} over {sample['contacts']:,} vehicle-ticks. A halt can still leave a conflict at the curb."
    p.para(393,222,note,411,10.9,14.5,TEAL if sample['accepted'] else WARM,3)
    before,total=stock_counts()
    p.section(393,273,'Parking at the curb')
    p.para(393,293,f"All {before} observed donor-side cars disappeared after a full road refresh in line01. Lane updates in line02 retained all {total} parking observations across six changes at +1 and +32 ticks. A car can appear several times.",411,10.6,14,INK,4)
    xs=[48,148,219,295,383,464,564,672,791]
    labels=['Run','Borrow','Stroke','Across','Restored','IDs','Rail hits','Opposing','Lane test']
    p.box(37,349,768,23,INK)
    for j,label in enumerate(labels):
        p.text(xs[j],365,label,10.1,BOLD,PAPER,'left' if j<2 else 'right')
    height=min(18,111/len(cases))
    for i,k in enumerate(cases):
        y=373+height*.75+i*height
        if i%2==0:p.box(37,y-.73*height,768,height,GRAY)
        fields=[k['run'],k['side'],str(k['width'])+' m',k['through'],k['original'],k['flags'],
                f"{k['contacts']:,}",f"{k['pairs']:,}",'Pass' if k['accepted'] else 'Fail']
        for j,v in enumerate(fields):
            colour=INK if j!=8 else TEAL if k['accepted'] else WARM
            p.text(xs[j],y,v,10.3,NUM if j not in (1,8) else BOLD,colour,'left' if j<2 else 'right',limit=93)
    p.para(37,503,"Across and Restored count linked passages during and after the loan. IDs count vehicles with rail overlaps. Rail hits count vehicle-ticks. Opposing counts pairs per tick. The lane test excludes street fixtures. Both straight rails in railF1 and railF2 crossed six lamps. The railF1 video failed 81 timing checks. Run lengths vary.",
           765,10.4,13.5,MUTED,3)
    p.end('Source   /   street/<run>/verification.json, motion.csv and parked_changes.csv     |     Engineering examples only')
