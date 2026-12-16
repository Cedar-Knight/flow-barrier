"""Do the measured demand episodes survive the wait to borrow a lane?"""
from layout import *

def decision_page(p):
    root=E/'street'
    sites=E/'eyes'/'sparse'
    cycles=table(root/'green_cycles.csv')
    waits=table(root/'exit_positions.csv')
    summary=[r for r in table(root/'exit_queue.csv') if r['phase']=='all']
    require(len(summary)==6 and sum(int(r['cycles']) for r in summary)==len(cycles) and
        sum(int(r['before']) for r in cycles)==len(waits),'Signal sample')
    busy=sum(int(r['before'])>0 for r in cycles)
    clear=sum(int(r['before'])>0 and int(r['end'])==0 for r in cycles)
    observed=sum(r['outcome']=='beyond' for r in waits)
    gaps=sum(r['outcome']=='unknown' for r in waits)
    require(observed+gaps==len(waits) and all(int(r['t_close'])-int(r['t_open'])==320 for r in cycles),'Exit results changed')
    red=sum(int(r['red_near']) for r in summary)
    green=sum(int(r['green_near']) for r in summary)
    shares=red/(red+green)
    red_time=sum(int(r['red_polls']) for r in summary)/sum(int(r['green_polls'])+int(r['red_polls']) for r in summary)
    p.title(7,'Interpretation    /    Timing','Would an extra lane open in time?',
        'The signal test and the camera study used separate runs. Their clocks give a scale for the decision.')
    p.section(37,139,'West exit    /    Last 60 metres    /    Six scripted and control runs')
    p.metric(37,177,f"{clear} / {busy}",'Queues empty at green end',TEAL)
    p.metric(234,177,f"{observed} / {len(waits)}",'Waiting vehicles seen outside')
    p.metric(433,177,f"{100*shares:.1f}%",'Near-stop samples on red',WARM)
    p.metric(639,177,f"{100*red_time:.1f}%",'Observed time on red')
    p.para(37,221,f"{busy} of {len(cycles)} full greens began with at least one near-stopped vehicle assigned to the westbound exit. At green end the assigned queue was empty in {clear} cases. Tracking the same vehicles across lane changes confirmed {observed} departures from the detection area. We could not confirm {gaps} because their records ended early. A departure can include a turn.",
           764,11.1,15,INK,4)
    p.rule(37,277,768)
    p.section(37,299,'Directional advice    /    Selected cameras')
    all_windows=table(sites/'horizons.csv')
    def row(name,mode,count=1):
        item,=[r for r in all_windows if r['run']==name and int(r['persistence'])==count and r['views']==mode]
        return item
    first=load(sites/'frozen.json')['run']
    second=load(sites/'holdout.json')['run']
    train=row(first,'selected')
    test=row(second,'selected')
    streak=row(second,'selected',2)
    neutral=row(second,'neutral')
    p.box(37,312,768,22,INK)
    x=[48,288,395,511,641,792]
    for i,k in enumerate(('Rule','Issued','Direction hits','False calls','All correct','Longest event')):
        p.text(x[i],327,k,10.3,BOLD,PAPER,'left' if i==0 else 'right')
    for j,(label,r) in enumerate([('Training',train),('Test',test),('Test, confirm twice',streak),('Test, always neutral',neutral)]):
        y=334+j*23
        if j%2==0:p.box(37,y,768,23,GRAY)
        if j==1:p.box(37,y,768,23,COOL)
        for i,value in enumerate((label,r['calls'],r['correct_active']+' / '+r['active'] if int(r['active']) else '—',r['false_action'],
            r['all_correct']+' / '+r['windows'],r['observed_max_ticks']+' ticks' if int(r['active']) else '—')):
            p.text(x[i],y+16,value,10.7,REG if i==0 else NUM,INK,'left' if i==0 else 'right')
    p.rule(37,426,768)
    p.para(37,444,f"An event is a series of matching 128-tick reference votes. The test had no active events. {test['missing']} missing estimates count as errors. Requiring two consecutive matching votes removed false calls. The always-neutral rule ignores images.",
           765,10.1,13.4,MUTED,2)
    measured=[int(r['start_to_open']) for r in table(root/'exchange_times.csv') if r['run'] in ('long04','dryT1','westT1')]
    require(len(measured)==3,'Missing comparison times')
    require(test['active']=='0','Review decision narrative')
    periods=table(E/'siting/controls/durations.csv')
    require(len(periods)==70,'Control road coverage')
    def largest(rows):
        return max(int(r['common_scale']) for r in rows)
    all_roads=largest(periods)
    screened=largest(r for r in periods if r['screen']=='test')
    target=largest(r for r in periods if r['site']=='3')
    p.section(37,483,'Demand duration    /    Three controls, 35 roads, both directions')
    p.para(37,503,f"We looked for one extra near-stopped vehicle on average and space downstream in consecutive 256-tick windows. For each direction, we took the longest event in each run and kept the shortest of the three. The best was {all_roads:,} ticks overall, {screened:,} on eligible roads and {target:,} on the trial road. Opening alone took {min(measured):,} to {max(measured):,} ticks. Test sustained demand next.",
           761,10.6,14.5,INK,3)
    p.end('Source   /   street/green_cycles.csv, exit_positions.csv, exchange_times.csv, eyes/sparse/horizons.csv and siting/controls/durations.csv')
