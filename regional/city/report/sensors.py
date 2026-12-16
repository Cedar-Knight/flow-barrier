"""Timing and accuracy use different clocks. Keep both denominators visible."""
from layout import *

def sensor_page(p,extensions=()):
    lookup={(r['group'],int(r['budget'])):r for r in table(E/'eyes/envelope.csv')}
    rates=[('unpaced_sweep',k,'Normal') for k in (5,10,25)]
    rates.extend(('paced_40',k,'Paced 40') for k in (5,10,25))
    for run,n in extensions:
        rate=next(v['capture'] for v in table(E/'eyes/blocks.csv') if v['run']==run)
        rates.append((run,n,'Paced '+rate if rate!='0' else 'Normal'))
    require(len(rates)<=8,'Keep one page for the camera results')
    p.title(4,'Camera performance','Fresh readings limit the camera budget',
        'Five sites usually met the timing rule at normal speed. Slower simulation allowed more sites to report together.')
    cols=[38,174,398,483,579,664,745,792]
    headers=['Run','Sites','Fresh per site','All fresh','Ticks/s','Correct','Missing','False']
    p.box(37,131,768,27,INK)
    for j,label in enumerate(headers):
        p.text(cols[j]+(10 if j==0 else 0),149,label,10.4,BOLD,PAPER,'left' if j==0 else 'right')
    for i,(g,n,name) in enumerate(rates):
        r=lookup[g,n]
        require(int(r['distinct_min'])==n,'Repeated mount')
        y=158+i*28
        if i%2==0:p.box(37,y,768,28,GRAY)
        if i in (3,6,7):p.rule(37,y,768)
        p.text(48,y+18,name,11.2)
        p.text(174,y+18,str(n),11.2,NUM,INK,'right')
        fresh=float(r['available_pct'])
        p.box(199,y+11,130,7,'#D9E4E7')
        if fresh>0:p.box(199,y+11,1.30*fresh,7,TEAL if i<3 else SKY)
        point_rate=f'{fresh:.2f}%' if 99.9<fresh<100 else f'{fresh:.1f}%'
        for j,s in enumerate([point_rate,f"{float(r['concurrent_pct']):.1f}%",f"{float(r['pooled_tps']):.1f}",
                r['correct_active']+'/'+r['active_all'],r['unavailable_active'],r['false_actions']],2):
            p.text(cols[j],y+18,s,11.2,NUM,WARM if j in (2,3) and fresh==0 else INK,'right')
    y=158+28*len(rates)
    p.rule(37,y,768)
    p.para(37,y+18,'Fresh per site uses every scheduled poll. All fresh requires all sites together. Correct counts direction calls against all active reference windows. Missing counts active windows without a valid estimate. False counts calls on neutral windows.',
           766,10.3,14,MUTED,2)
    p.section(37,437,'Two different clocks')
    p.para(37,459,'Polls run every 8 ticks. Valid readings are at most 28 ticks old, cover at least 104 of 128 ticks and have no gap over 21 ticks. Paced labels show the render clock setting. Ticks/s gives measured simulation speed.',
          347,11,15.8,INK,5)
    p.section(426,437,'What the cameras knew')
    p.para(426,459,'The worker received images, timing and calibration. The engine supplied an independent road-plane reference. A demand estimate could never override the separate clearance check.',
          369,11,15.8,INK,5)
    p.text(37,531,'The sweeps used different locations, time windows and tracker settings. The rows do not isolate the effect of adding a camera.',
        10.2,REG,MUTED,limit=768)
    p.end('Source   /   eyes/envelope.csv, blocks.csv and accuracy.csv     |     Normal includes speed02-04. Paced 40 includes pace02-03.')
