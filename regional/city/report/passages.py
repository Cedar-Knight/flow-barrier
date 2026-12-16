"""Show both denominators and adverse conditions for every scheduled comparison."""
from layout import *

def signed(x):
    return f'{float(x):+.3f}'

def crossing_page(p,trial,control):
    root=E/'street'
    path=root/(trial+'-'+control)
    data=[r for r in table(path/'travel.csv') if r['pad']=='24' and r['phase']=='all']
    study=table(root/'study.csv')
    criteria=load(root/'selection.json')
    require((criteria['trial'],criteria['control'])==(trial,control) and len(study)==3,'Different trial selection')
    methods=load(path/'timing.json')
    require(methods['main_inset_m']==24 and methods['cadence']==8 and methods['mechanism_verified'],'Wrong crossing definition')
    distance,={round(float(r['metres'])) for r in data}
    p.title(3,'Road travel    /    Repeat checks','What happened in each direction',
        f"Two lines {distance} m apart measure travel on the straight section. The times exclude the approaches and junctions.")
    def header(y,names,columns,left=1):
        p.box(37,y,768,26,INK)
        for i,s in enumerate(names):
            p.text(columns[i],y+17,s,10.3,BOLD,PAPER,'left' if i<left else 'right')
    p.section(37,142,'Passages over the full run')
    p.text(805,142,'Elapsed simulation ticks for confirmed passages',10.2,REG,MUTED,'right')
    xs=[48,190,354,450,575,682,792]
    header(153,['Direction','Arm','Entries','Confirmed','Unconfirmed','Median','90th pct.'],xs,2)
    for i,(direction,arm) in enumerate([('priority',control),('priority',trial),('opposite',control),('opposite',trial)]):
        a,=[v for v in data if v['direction']==direction and v['run']==arm]
        require(int(a['entries'])==int(a['completed'])+int(a['unconfirmed']),'Entry count changed')
        y=179+i*26
        if i%2==0:p.box(37,y,768,26,GRAY)
        p.text(48,y+17,'Gains a lane' if direction=='priority' else 'Gives up a lane',11,BOLD)
        p.text(190,y+17,'Trial' if i%2 else 'Control',11,REG)
        for j,f in enumerate(['entries','completed','unconfirmed','median_ticks','p90_ticks'],2):
            cell=(f"{float(a[f]):.1f}" if a[f] else '—') if f.endswith('_ticks') else a[f]
            p.text(xs[j],y+17,cell,11.3,NUM,INK,'right')
    p.rule(37,283,768)
    p.para(37,301,'A confirmed passage needs an uninterrupted track across all four links. We interpolate between samples eight ticks apart. Local exits, turns, gaps and unfinished trips can change which vehicles enter the time comparison.',
        766,10.6,14.4,MUTED,2)
    p.section(37,351,'Scripted tests on the same road')
    p.text(805,351,'Near-stop change in percentage points',10.2,REG,MUTED,'right')
    xs=[48,170,431,557,669,792]
    header(362,['Pair','Mechanism','Linked trips','City','Study road','Rain gap*'],xs,2)
    for i,r in enumerate(study):
        y=388+25*i
        if i%2==0:p.box(37,y,768,25,GRAY)
        status={'passed':'Passed','movement_flag':'Movement flagged','traffic_or_route':'Insufficient use',
           'cancelled':'Cancelled','ended_closed':'Still closed','ended_borrowed':'No return','lost_followup':'Lost follow-up',
           'short_followup':'Short follow-up','never_opened':'No opening','admission_flag':'Admission flagged'}.get(r['result'],r['result'].replace('_',' '))
        setting=load(root/(r['trial']+'-'+r['control'])/'setup.json')
        delta=setting['weather']['rain']
        p.text(48,y+17,r['label'],11,BOLD)
        p.text(170,y+17,status,10.8,REG,TEAL if status=='Passed' else WARM,limit=170)
        p.text(431,y+17,r['linked'] or '—',11.3,NUM,INK,'right')
        for x,v in [(557,r['city_pp']),(669,r['corridor_pp'])]:
            p.text(x,y+17,signed(v),11.3,NUM,TEAL if float(v)<0 else WARM,'right')
        p.text(792,y+17,f'{delta:.3f}',11.2,NUM,INK,'right')
    p.rule(37,463,768)
    require(all(load(root/(r['trial']+'-'+r['control'])/'setup.json')['loaded_fleet']['all_vehicle_fields_identical']
            for r in study[1:]),'Dry pair fleet mismatch')
    east,west=study[1:]
    require(east['result']=='movement_flag' and west['result']=='traffic_or_route','Review diagnostic captions')
    inlet,=[r for r in table(root/'entrance.csv') if r['arm']==west['trial']]
    p.para(37,482,f"* Maximum rain gap. Both dry pairs started with matching vehicle records. The east trial had {east['overlap_samples']} opposing overlap samples at the entrance. In the west trial, {inlet['no_direct']} of {inlet['entries']} entries came from lanes without a direct turn into the loan. No driver used it. Both trials failed the checks, so playback uses the natural-weather pilot. Linked trips count full crossings of the borrowed lane.",
        765,10.6,14.6,MUTED,4)
    p.end('Source   /   street/study.csv, study_counts.csv and '+trial+'-'+control+'/travel.csv     |     protocol.md')
