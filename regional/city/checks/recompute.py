"""Recalculate published results from compact ledgers. No game or extra packages.

This verifies arithmetic and consistency, not the source simulation. For the
raw vehicle, audio and rendering audits, use the corresponding lab scripts.
"""
import argparse
import csv
import json
import hashlib
import math
from pathlib import Path
from statistics import median,fmean
from collections import Counter
from array import array
import sys

CITY=Path(__file__).resolve().parents[1]
E=CITY/'evidence'
OUT=CITY.parents[1]/'output'

def check(x,why):
    if not x:raise ValueError(why)
def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))
def table(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def near(x,y,tol=.000011):
    check(abs(float(x)-float(y))<tol,f'Mismatch {x} and {y}')
def quantile90(values):
    s=sorted(values);u=.9*(len(s)-1);j=math.floor(u)
    return s[j]+(s[math.ceil(u)]-s[j])*(u-j)

def passages(folder):
    rows=table(folder/'passages.csv')
    metrics=table(folder/'travel.csv')
    check(len(metrics)==2*3*2*6,'Travel coverage')
    for x in metrics:
        lo,hi=int(x['lo']),int(x['hi'])
        cohort=[v for v in rows if all(v[k]==x[k] for k in ('run','pad','direction')) and lo<float(v['entry_tick'])<=hi]
        times=[float(v['duration']) for v in cohort if v['status']=='passed']
        check(len(times)==int(x['completed']) and len(cohort)==int(x['entries']) and
              len(cohort)-len(times)==int(x['unconfirmed']),'Unaccounted entry')
        if times:
            near(median(times),x['median_ticks'],.0051)
            near(quantile90(times),x['p90_ticks'],.0051)
            near(fmean(times),x['mean_ticks'],.0051)
        else:check(all(x[k]=='' for k in ('mean_ticks','median_ticks','p90_ticks')),'Missing denominator')
    return len(rows)

def results():
    root=E/'street'
    selected=read(root/'selection.json')
    cases=table(root/'study.csv')
    check([r['trial'] for r in cases]==['long04','dryT1','westT1'],'Incorrect study order')
    passed=[r for r in cases if r['result']=='passed']
    first=next((r for r in passed if r['weather']=='dry-v1'),passed[0])
    check(all(selected[k]==first[k] for k in ('control','trial')),'Outcome-dependent pair choice')
    counts={r['run']:r for r in table(root/'study_counts.csv')}
    check(len(counts)==6,'Six independent reloads required')
    for case in cases:
        a,b=case['control'],case['trial']
        proof=read(root/b/'verification.json')
        check(proof['mechanism_verified']==(case['result']=='passed'),'Wrong trial status')
        check(proof['vehicles']['borrowed']['linked']==int(case['linked']),'Borrower mismatch')
        folder=root/(b+'-'+a)
        setup=read(folder/'setup.json')
        if case['weather']=='dry-v1':
            check(setup['loaded_fleet']['all_vehicle_fields_identical'],'First vehicle ledger')
            for arm in ('control','trial'):
                data=setup['weather_audit'][arm]
                check(data['samples']==33793 and data['observed_nonzero_after_clamp']==0,'Weather coverage')
        check(read(folder/'timing.json')['mechanism_verified']==proof['mechanism_verified'],'Trial qualification')
        samples={(p['run'],p['phase'],p['zone']):p for p in table(folder/'samples.csv')}
        changes=table(folder/'differences.csv')
        check(len(samples)==72 and len(changes)==36,'Phase or zone missing')
        for v in changes:
            values=[]
            for role,run in (('control',a),('trial',b)):
                p=samples[run,v['phase'],v['zone']]
                n,q=int(p['vehicle_samples']),int(p['near_stop_samples'])
                check(0<=q<=n and int(p['hi'])-int(p['lo'])==8*int(p['snapshots']),'Clock or count mismatch')
                if n:
                    rate=q*100/n
                    near(rate,p['near_stop_pct']);near(rate,v[role+'_pct'])
                    values.append(rate)
                else:check(not p['near_stop_pct'] and not v[role+'_pct'],'Filled missing rate')
                if v['phase']=='all':
                    check(int(p['lo'])==0 and int(p['hi'])==32768,'Incomplete study')
                    for key in ('vehicle_samples','near_stop_samples'):
                        check(sum(int(samples[run,t,v['zone']][key]) for t in
                             ('before','withdraw','loan','return','restored'))==int(p[key]),'Phase partition')
                    zone=v['zone']
                    if zone in ('city','corridor'):
                        check(n==int(counts[run][zone+'_samples']) and q==int(counts[run][zone+'_stopped']),'Full-time audit')
                        near(rate,case[zone+'_'+role])
            if len(values)==2:
                diff=values[1]-values[0]
                near(diff,v['difference_pp'])
                if v['phase']=='all' and v['zone'] in ('city','corridor'):near(diff,case[v['zone']+'_pp'])
            else:check(not v['difference_pp'],'Missing change treated as zero')
        n=passages(folder)
        print(f"{a} -> {b}    {case['result']}    city {float(case['city_pp']):+.3f} pp    road {float(case['corridor_pp']):+.3f} pp    {n} passage records including sensitivity checks")
    return selected

def playback(selected):
    path=E/'view'
    player=read(path/'current.json')
    check(all(selected[k]==player[k] for k in ('trial','control')),'Wrong player selection')
    pair=path/(player['trial']+'-'+player['control'])
    maps=read(pair/'maps.json')
    check(sha(pair/'maps.json')==player['maps_sha256'],'Changed road metadata')
    for f,d in maps['files'].items():
        check(sha(pair/f)==d,'Map source '+f)
    image=array('h')
    image.frombytes((pair/'overlay.bin').read_bytes())
    if sys.byteorder!='little':image.byteswap()
    arms,steps,n=maps['shape']
    check(arms==2 and steps*n*2==len(image),'Wrong road matrix shape')
    refs=table(pair/'timeline.csv')
    changes=table(path/player['clip']/'changes.csv')
    check(len(changes)==steps and len(refs)==2*steps,'Missing replay frames')
    packed=array('h')
    for j,row in enumerate(changes):
        x=image[j*n:(j+1)*n]
        y=image[(j+steps)*n:(j+steps+1)*n]
        ref,study=refs[j],refs[j+steps]
        check(row['tick']==ref['t']==study['t'] and ref['frame']==study['frame'],'Mismatched windows')
        check(int(ref['colored'])==sum(i>=0 for i in x) and int(study['colored'])==sum(i>=0 for i in y),'Coverage')
        delta=[v-u if min(u,v)>=0 else -32768 for u,v in zip(x,y)]
        packed.extend(delta)
        full=[d for d in delta if d!=-32768]
        check([len(full),sum(v<0 for v in full),full.count(0),sum(v>0 for v in full)]==
              [int(row[k]) for k in ('observed','fewer','same','more')],'Map totals')
        near(100*(int(study['stopped'])/int(study['car_samples'])-int(ref['stopped'])/int(ref['car_samples'])),row['city_pp'])
    if sys.byteorder!='little':packed.byteswap()
    for name in ('clip','rehearsal'):
        receipt=read(path/player[name]/'view.json')
        check(hashlib.sha256(packed.tobytes()).hexdigest()==receipt['changes_sha256'] and
              receipt['max_outside']==0 and receipt['renders']==(576 if name=='clip' else 6),'Replay mismatch')
    print(f"Signed changes   {steps} intervals x {n} road segments    {n*steps:,} cells")
    if 'overview' in player:
        whole(pair,player,hashlib.sha256(packed.tobytes()).hexdigest())
    return player

def whole(pair,player,windows):
    report=read(pair/'overview.json')
    viewer=read(pair.parent/player['overview']/'view.json')
    check(sha(pair/'overview.json')==player['overview_sha256']==viewer['overview'] and
          viewer['changes_sha256']==windows and viewer['sources']==report['names']==[player['control'],player['trial']],
          'Full-horizon player mismatch')
    check(viewer['renders']==6 and viewer['max_outside']==0 and viewer['anchor']==32768,'Full-horizon rendering')
    for f,d in report['files'].items():check(sha(pair/f)==d,'Full-horizon file '+f)
    counts={r['run']:r for r in table(E/'street/study_counts.csv')}
    grid=table(pair/'link_counts.csv')
    ids=[int(r['segment']) for r in table(pair/'roads.csv')]
    arms=table(pair/'total.csv')
    check(len(arms)==2 and len(ids)==len(set(ids)) and len(grid)==2*len(ids),'Whole-horizon coverage')
    check(arms[0]['frame']==arms[1]['frame'] and report['period']==8 and
          report['threshold']==dict(samples=128,identities=4,blocks=4,block_ticks=256),'Horizon definition')
    # Derive rounded values by integer arithmetic, using nearest-even ties.
    layers=[]
    for i,s in enumerate(arms):
        check(i==int(s['arm']) and int(s['ticks'])==32768,'Overall clock')
        study=counts[report['names'][i]]
        for k,g in [('samples','city_samples'),('stopped','city_stopped'),('road','corridor_samples'),('road_stopped','corridor_stopped')]:
            check(s[k]==study[g],'Whole-horizon study coverage')
        links=[r for r in grid if int(r['arm'])==i]
        check([int(r['segment']) for r in links]==ids,'Whole-horizon segment order')
        layer=[]
        for r in links:
            n,h,lives,blocks=map(int,(r['samples'],r['stopped'],r['identities'],r['blocks']))
            check(0<=h<=n and 0<=lives<=n and 0<=blocks<=min(n,128) and
                  (n==0)==(blocks==0)==(lives==0),'Invalid link samples')
            mark=-1
            if n>=128 and lives>=4 and blocks>=4:
                q,rem=divmod(h*1000,n)
                mark=q+int(2*rem>n or (2*rem==n and q%2))
            check(mark==int(r['color']),'Incorrect road color')
            layer.append(mark)
        for k,g in [('samples','located'),('stopped','map_stopped')]:
            check(sum(int(r[k]) for r in links)==int(s[g])<=int(s[k]),'Whole-horizon map conservation')
        check(len(layer)-layer.count(-1)==int(s['eligible']),'Count of supported links')
        layers.append(layer)
    signed=array('h',(b-a if min(a,b)>=0 else -32768 for a,b in zip(*layers)))
    valid=[v for v in signed if v!=-32768]
    if sys.byteorder!='little':signed.byteswap()
    check(hashlib.sha256(signed.tobytes()).hexdigest()==viewer['whole_map'],'Wrong full map')
    categories=[len(valid),sum(i<0 for i in valid),valid.count(0),sum(i>0 for i in valid)]
    check(categories==[int(report[k]) for k in ('valid','fewer','same','more')],'Incorrect road-change count')
    print('Whole-run layer    %d supported    %d lower    %d tied    %d higher'%tuple(categories))

def rail_motion(folder):
    proof=read(folder/'verification.json')
    rail=read(folder/'rail.json')
    check(rail==proof['rail'],'Rail audit mismatch')
    geometry=rail['geometry']
    check(geometry['shift_m'] in (4,5) and [geometry[k] for k in ('links','step_count','span_m')]==[136,416,272],'Rail geometry')
    movement=rail['movement']
    body=rail['body']
    last=before=hits=held=unknown=extra=0
    spans=[]
    veto=[]
    counts=[0,0]
    turns=[int(r['tick']) for r in table(folder/'actions.csv') if r['action']=='INVERT_CLOSED']
    check(len(turns)==2 and turns[0]<turns[1],'Missing closed inversion')
    for sample in table(folder/'motion.csv'):
        r={k:int(v) for k,v in sample.items()}
        t=r['tick'];back=r['returning'];after=r['after']
        check(t>last and before==r['before'] and 0<=after<=416 and back in (0,1),'Rail order')
        last=t
        unknown+=int(r['unknown']>0); hits+=r['contacts']
        if 0<before<416:held+=r['contacts']
        if r['due']:
            check(r['armed']==r['scan']==1 and r['units']>0 and t>r['entered']+416 and
                  r['state']==1+back and (t<=turns[0] if not back else turns[0]<t<=turns[1]),'Open rail motion')
            extra+=int(t%32!=0)
            clear=r['signal']==1 and not any(r[k] for k in
                ('physical','parked','current','reservations','unknown','pending','swept_live','swept_parked','contacts'))
            if clear:
                check(after-before==1-2*back,'Stroke direction')
                counts[back]+=1
                if spans and spans[-1][1]+1==t and (spans[-1][3]>spans[-1][2])==bool(1-back):
                    spans[-1][1]=t;spans[-1][3]=after
                else:spans.append([t,t,before,after])
            else:
                check(after==before,'Motion during veto')
                veto.append(t)
        else:check(after==before,'Unscheduled motion')
        before=after
    check(before==0 and counts==[416,416] and sum(counts)==movement['on_ticks'] and
          spans==movement['spans'] and veto==movement['stopped_due'] and extra==movement['extra_path_scans'],
          'Rail timeline mismatch')
    check(hits==body['contacts'] and body['contact_while_advancing']==0 and
          held==body['partway_contacts'] and unknown==rail['unknown_ticks'],'Rail proximity mismatch')
    if hits:
        rows=table(folder/'rail_contacts.csv')
        check(sum(int(x['samples']) for x in rows)==hits and all(int(x['end'])-int(x['begin'])+1==int(x['samples'])
              and int(x['advancing'])==0 for x in rows),'Rail episodes do not reconcile')
    check(rail['verified']==(hits==0 and body['min_gap_m']>.0005 and unknown==0) and
          (not proof['mechanism_verified'] or rail['verified']),'Rail acceptance')
    print(f"{folder.name}   {sum(counts)} steps    {hits} vehicle-tick overlaps    accepted {proof['mechanism_verified']}")

def rails():
    folders=[p.parent for p in sorted((E/'street').glob('*/rail.json')) if (p.parent/'verification.json').exists()]
    check(folders,'Missing rail evidence')
    for p in folders:rail_motion(p)

def isolation():
    path=E/'quiet'
    log=table(path/'runs.csv')
    meta=read(path/'summary.json')
    check(len(log)==len({x['run'] for x in log})==meta['runs'],'Unaccounted launches')
    for k in ('checks','desktop_samples','sessions','restored','foreground_hits','visible_to_user'):
        check(sum(int(x[k]) for x in log)==meta[k],'Isolation metric '+k)
    check(meta['foreground_hits']==meta['visible_to_user']==0 and meta['restored']==meta['sessions'],'Unexpected desktop or sound result')
    check(all(x['save_metadata']=='unchanged' and int(x['restored'])==int(x['sessions']) for x in log),'Restoration or save metadata')
    print(f"Background launches   {len(log)}    game session restores   {meta['restored']}")

def cameras():
    path=E/'eyes'
    timing=table(path/'blocks.csv')
    score=table(path/'accuracy.csv')
    for group in table(path/'envelope.csv'):
        def matches(row):
            return row['run'] in group['runs'].split() and row['budget']==group['budget']
        data=[r for r in timing if matches(r)]
        quality=[r for r in score if matches(r)]
        check(len(data)==len(quality)==int(group['blocks']),'Detector clock')
        for k in ('usable','expected','ticks','wall_s','concurrent_all','opportunities'):
            check(all(float(r[k])>=0 for r in data),'Camera budget')
        def total(k):return sum(float(r[k]) for r in data)
        near(total('ticks')/total('wall_s'),group['pooled_tps'],.00051)
        near(total('usable')*100/total('expected'),group['available_pct'],.00051)
        near(total('concurrent_all')*100/total('opportunities'),group['concurrent_pct'],.00051)
        for k in ('windows','valid','no_reading','correct_active','false_actions','reverse_calls','unavailable_active','active_all'):
            check(sum(int(r[k]) for r in quality)==int(group[k]),'Observation quality')
    print(f"Camera timing   {len(timing)} blocks")

def sparse():
    folder=E/'eyes/sparse'
    training=read(folder/'frozen.json')
    test=read(folder/'holdout.json')
    check(test['frozen']==sha(folder/'frozen.json') and test['selected']==training['selected'] and
          training['run']!=test['run'] and training['end']==test['begin_exclusive'],'Site split')
    for data in (training,test):
        def evidence(role):
            path=folder/(data['run']+'_'+role+'.csv')
            check(sha(path)==data[role],'Placement evidence '+role)
            return table(path)
        windows=evidence('votes')
        scores=evidence('scores')
        budgets=evidence('budgets')
        check(len(scores)==31 and len(windows)==94 and len(budgets)==5,'Site count')
        truth=[int(v['ref']) for v in windows]
        for row in scores:
            key='slots_'+row['slots'].replace(' ','')
            rgb=[int(w[key]) if w[key] else None for w in windows]
            check(row['selected']==str(int(row['slots'].split()==list(map(str,data['selected']['0'])))),'Choice')
            joint=Counter(zip(truth,rgb))
            avg=fmean(joint[k,k]/n for k,n in Counter(truth).items())
            near(avg*100,row['balanced_pct'],.000051)
            check(joint[-1,1]+joint[1,-1]==int(row['reverse']) and
                  joint[0,1]+joint[0,-1]==int(row['false_action']) and
                  sum(x==y for x,y in zip(truth,rgb))==int(row['agreement']) and
                  rgb.count(None)==int(row['missing']),'Vote confusion')
        for row in budgets:
            eligible=[x for x in scores if x['budget']==row['budget']]
            near(fmean(float(x['balanced_pct']) for x in eligible),row['random_balanced_pct'],.000051)
        evidence('rgb');evidence('reference')
        item,=[v for v in scores if v['selected']=='1']
        print(f"{data['run']}   slots {item['slots']}   {item['agreement']} of {len(windows)} correct    balanced {item['balanced_pct']}%")

def media(player):
    view=E/'view'
    for name,label in (('clip01','AA'),(player['clip'],'AB')):
        check(sha(OUT/f'Tidal-City-{label}.mp4')==read(view/name/'video.json')['video_sha256'],'Replay video '+label)
    choices=list((E/'film').glob('*/highlight.json'))
    film=OUT/'Tidal-City-Street.mp4'
    if film.exists():
        h=sha(film)
        expected,=[x for x in choices if read(x)['video_sha256']==h]
        receipt=read(expected)
        check(read(E/'street'/receipt['run']/'verification.json')['mechanism_verified'],'Invalid film trial')
        source=table(expected.parent/'frame_map.csv')
        check(len(source)==receipt['decoded'] and all(int(p['frame'])==i for i,p in enumerate(source)) and
              all(float(a['tick'])<float(b['tick']) for a,b in zip(source,source[1:])),'Clip sequence')
        print(f"Street video   {len(source)} chronological source frames")
    print("A/A and A/B video checksums match")

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--media',action='store_true',help='Also check the locally encoded clips')
    options=cli.parse_args()
    choice=results()
    viewer=playback(choice)
    rails()
    isolation()
    cameras()
    sparse()
    if options.media:media(viewer)
    print('Summary ledgers verified. Raw source audits require the original game recordings.')
