"""Recalculate published results from compact ledgers. No game or extra packages.

This verifies arithmetic and consistency, not the source simulation. For the
raw vehicle, audio and rendering audits, use the corresponding lab scripts.
"""
import argparse
import csv
import json
import hashlib
import math
from fractions import Fraction
from itertools import combinations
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

def check_street_settings(record,inputs):
    settings={'lane_refresh':'refresh','turn_limit':'turn-limit','west_inlet':'west-inlet','rail':'rail',
              'end_guard':'end-guard','arrival_gate':'arrivals','departure_gate':'departures',
              'film':'film','channel':'channel','curb_freeze':'curb-freeze'}
    for switch,stem in settings.items():
        check(record.get(switch)==int(stem+'.txt' in inputs),'Wrong setting '+switch+' in '+record['run'])
    if record['departure_gate']:
        check(record['arrival_gate'] and 'departures-stopped.csv' in inputs and 'departures.csv' in inputs,
              'Missing departure record')


def attempt_register():
    root=E/'street'
    records=table(root/'attempts.csv')
    log={p.parent.name:read(p) for p in root.glob('*/account.json')}
    check(records and len(log)==len(records) and set(log)=={x['run'] for x in records},'Missing street attempt')
    count=Counter()
    for row in records:
        name=row['run'];part=log[name]
        check_street_settings(part,read(root/name/'audit.json')['files'])
        check(row=={k:'' if v is None else str(v) for k,v in part.items()},'Attempt summary '+name)
        result=row['screen_result']
        control=row['mode'] in ('eligibility_only','signal_control')
        check(control==(result=='control'),'Misclassified control')
        count['control' if control else 'active']+=1
        if part['rail']:count['rail']+=1
        if part['opened']:
            path=root/name/'vehicles.csv'
            links=[v for v in table(path) if v['phase']=='borrowed' and v['linked']=='1'] if path.exists() else []
            check(len({q['identity'] for q in links})==len(links)==part['linked'],'Vehicle witness count '+name)
        if result!='passed':continue
        proof=read(root/name/'verification.json')
        check(not control and part['completed'] and part['original_at_end'] and
              part['restored']>part['opened']>0 and part['return_probe'] and part['linked']>0 and
              proof['mechanism_verified'] and proof['vehicles']['borrowed']['linked']==part['linked'],
              'Unfinished street trial '+name)
        count['passes']+=1
        if part['rail']:
            check(part['rail_approved'] and proof['rail']['verified'] and
                  part['rail_contacts']==proof['rail']['body']['contacts']==0,'Unresolved rail trial '+name)
            count['rail_passes']+=1
    print(f"Trials           {count['control']} controls   {count['passes']}/{count['active']} active passes"
          f"   {count['rail_passes']}/{count['rail']} articulated passes   mixed configurations")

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

def clearance():
    folder=E/'street'
    data=table(folder/'wait_checks.csv')
    causes=table(folder/'wait_causes.csv')
    runs={r['run']:r for r in table(folder/'exchange_times.csv') if r['open'] and
          (folder/r['run']/'verification.json').is_file()}
    check({x['run'] for x in data}=={x['run'] for x in causes}==runs.keys() and len(runs)==len(causes),'Opening scan roster')
    for row in causes:
        name=row['run']
        source=runs[name]
        begin,finish=int(source['withdraw']),int(source['open'])
        polls=[p for p in data if p['run']==name]
        check([int(r['tick']) for r in polls]==list(range(begin+32,finish+1,32)) and
              (begin,finish,finish-begin,len(polls))==tuple(int(row[k]) for k in ('withdraw','opening','delta','scans')),
              'Opening clock')
        owners={int(t['tick']):t for t in table(folder/name/'holders.csv')}
        import gzip
        import io
        raw=gzip.decompress((folder/name/'owners.csv.gz').read_bytes())
        check(hashlib.sha256(raw).hexdigest()==read(folder/name/'audit.json')['files']['owners.csv'],'Path owner source')
        details={}
        for q in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
            details.setdefault(int(q['tick']),[]).append(q)
        solo=[]
        classes=Counter()
        reserved=[]
        census=[]
        for s in polls:
            tick=int(s['tick'])
            path=int(s['reservations'])
            body=any(int(s[k]) for k in ('physical','current','parked'))
            if path:reserved.append(tick)
            kind=('signal' if s['available']=='0' else 'unresolved' if int(s['pending'])+int(s['unknown']) else
                  ('path_and_body' if path else 'body_only') if body else 'path_only' if path else 'clear_at_poll')
            check(kind==s['kind'],'Unmatched veto class')
            classes[kind]+=1
            single=False
            if tick%256==0:
                holder=owners[tick]
                listings=details.get(tick,[])
                units={q['unit'] for q in listings}
                slots={q['id'] for q in listings if q['type']=='vehicle'}
                check(len(units)==path and len(slots)==int(s['vehicles']),'Raw unit census')
                single=len(units)>1 and len(slots)==1 and {q['type'] for q in listings}=={'vehicle'}
                if single:
                    check(slots=={s['single_holder']} and all(abs(float(q['distance'])-float(s['midpoint_m']))<.0001
                          for q in listings),'Single holder witness')
                    solo.append(float(s['midpoint_m']))
                check(int(holder['path_units'])==path and s['vehicles']==holder['vehicle_slots'] and
                      s['services']==holder['service_lifetimes'],'Owner census mismatch')
                if path:census.append(int(s['services'])>0)
            else:check(s['vehicles']==s['services']=='','Between-census data')
            if not single:check(s['single_holder']==s['midpoint_m']=='','Unexpected holder')
        check(len(solo)==int(row['multiple_units_one_vehicle']) and
              (str(max(solo)) if solo else '')==row['farthest_single_m'],'Single holder summary')
        for k in ('path_only','path_and_body','body_only','unresolved','signal','clear_at_poll'):
            check(classes[k]==int(row[k]),'Veto class count')
        near(100*classes['path_only']/len(polls),row['path_only_pct'],.000051)
        check(row['last_route']==(str(max(reserved)) if reserved else '') and
              (sum(census),len(census))==(int(row['with_service']),int(row['owner_polls_with_routes'])),'Reservation timeline')
    print(f"Opening scans   {len(data):,} samples in {len(causes)} runs")

def release():
    street=E/'street'
    cycles=table(street/'green_cycles.csv')
    observations=table(street/'exit_positions.csv')
    totals=table(street/'exit_queue.csv')
    expected={x[arm] for x in table(street/'study.csv') for arm in ('trial','control')}
    check({v['run'] for v in cycles}==expected and len(totals)==2*len(expected),'Study runs')
    outcomes=Counter()
    for row in observations:
        complete=int(row['observed'])==41 and row['last_tick']==row['t_close']
        a,b=float(row['final_m']),float(row['final_offset'])
        expected_result='unknown' if not complete else 'beyond' if a<0 or abs(b)>9 else 'upstream' if a>=60 else (
             'still' if int(row['final_speed_100'])<10 else 'moving_inside')
        check(expected_result==row['outcome'] and 0<=float(row['first_m'])<60,'Final position')
        outcomes[expected_result]+=1
    index=set()
    for c in cycles:
        key=c['run'],c['t_open']
        check(key not in index and int(c['t_close'])-int(c['t_open'])==320,'Green interval')
        index.add(key)
        group=[r for r in observations if (r['run'],r['t_open'])==key]
        check(len(group)==int(c['before'])==len({r['identity'] for r in group}),'Waiting population')
        for result in ('beyond','upstream','unknown','moving_inside','still'):
            check(int(c[result])==sum(r['outcome']==result for r in group),'Follow-up class')
    check(len(observations)==sum(int(r['before']) for r in cycles),'Window accounting')
    for name in expected:
        selected=[r for r in cycles if r['run']==name]
        poses=[int(r['t_open']) for r in selected]
        check(poses==list(range(1184,32768-320+1,1504)),'Complete green interval count')
        for mode in ('all','loan'):
            result,=[r for r in totals if r['run']==name and r['phase']==mode]
            subset=[r for r in selected if mode=='all' or r['phase']==mode]
            check(len(subset)==int(result['cycles']) and
                  sum(int(r['before'])>0 and not int(r['end']) for r in subset)==int(result['cleared']) and
                  sum(int(r['before']) for r in subset)==int(result['near_before']),'Light phase totals')
            red,green=int(result['red_near']),int(result['green_near'])
            if red+green:near(100*red/(red+green),result['red_fraction_pct'],.00051)
    print(f"West exit   {len(cycles)} greens   {outcomes['beyond']} of {len(observations)} waiting observations outside at green end")

def cinema_record(screen,player):
    ref=read(screen/'view.json')['scene']
    name=ref['run']
    root=E/'film'/name
    movie=read(root/'highlight.json')
    source=read(E/'street'/name/'verification.json')
    timing=read(root/'clock.json')
    check(name==player['scene']==movie['run'] and name not in (player['trial'],player['control']) and
          ref['video_sha256']==movie['video_sha256']==player['scene_sha256'] and
          source['mechanism_verified'] and source['rail']['verified'] and timing['passed'] and
          timing['rail']==source['rail']['files']['rail.csv'] and ref['return_to_road'],'Scene validity')
    log=table(screen/'scene.csv')
    n=movie['decoded']
    rate=movie['fps']
    check(n==len(log)==ref['frames'] and ref['rate']==rate and
          all(int(q['index'])==i and int(q['game_frame'])==ref['game_frame'] and q['detail']==q['whole']=='1'
              for i,q in enumerate(log)) and len({q['map'] for q in log})==1,'Lost movie or map drift')
    check(all(int(k['unity'])>int(q['unity']) and float(k['seconds'])>float(q['seconds'])
              for q,k in zip(log,log[1:])) and int(log[rate]['unity'])-int(log[rate-1]['unity'])==ref['paused_frames']
          and ref['paused_frames']>=12,'Incomplete pause')
    positions={int(q['source_frame']):int(q['frame']) for q in table(root/'frame_map.csv')}
    visible=table(root/'visibility.csv')
    chapters=[positions[min(int(r['frame']) for r in visible if int(r['returning'])==part and int(r['matched'])>=3)]
              for part in (0,1)]
    chapters.insert(1,positions[int(movie['linked_example']['first_frame'])])
    check(chapters==ref['chapters']==[v['index'] for v in ref['first_after_seek']] and
          0<chapters[0]<chapters[1]<chapters[2]<n and
          [v['index'] for v in ref['stills']]==[5,n//4,n//2,3*n//4,n-2],'Chapter order')
    check(all(s['correlation']>.94 and s['mae']<11 and s['inverted_mae']>s['mae']+8
              for s in ref['stills']+ref['first_after_seek']),'Misaligned playback')
    check(round(float(log[-1]['seconds']),3)==ref['elapsed_s'],'Cinema time')
    if screen.name!='cinema01':
        rr=ref['redraw']
        rendered=table(screen/'images.csv')[-1]
        previous=next(x for x in read(screen/'view.json')['stills'] if x['name']=='view-5.png')
        check(rr['sim']==ref['game_frame'] and rr['draws']==int(rendered['drawn']) and rr['rounds']>=1 and
              rr['paint']>0 and rr['uploads']==n+3 and 0<rr['upload_ms']<ref['elapsed_s']*1000 and
              rr['original']==previous['sha'] and rr['returned']==sha(screen/'restored-map.png') and
              0<=rr['mae']<6 and 0<=rr['road_mae']<6,'Map return')
        if screen.name!='cinema02':
            check(rr['world_restored'] and 0<=rr['masked_frames']<=rr['uploads'] and
                  (rr['masked_frames']==0 or rr['original_mask']==rr['returned_mask']!=0),'Camera restore')
    print('Game cinema   ',n,'frames + 3 verified seeks. Map paused and restored')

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
        if player.get('breakdown'):
            sys.path.insert(0,str(CITY/'view'))
            from direction_check import verify
            screen=path/player['overview']
            stats=verify(pair,E/'street'/pair.name,screen,[player['control'],player['trial']])
            seen=read(screen/'view.json')['directions']
            if 'intervention' in player:
                sys.path.insert(0,str(CITY/'checks'))
                import cycle_ledger
                check(cycle_ledger.actions(pair)==player['intervention']==read(screen/'view.json')['intervention'] and
                    player['action_source']==sha(E/'street'/player['trial']/'actions.csv')==read(screen/'view.json')['action_source'],
                    'Player admission clock')
            check(all(seen[k]==v for k,v in stats.items()) and stats['file']==player['directions_sha256'] and
                  stats['details']==player['direction_spec'],'Directions not bound to selected view')
            print('Directional cells   ',stats['cells'],'    full-run values   ','  '.join(stats['labels']))
    if player.get('scene'):
        cinema_record(path/player['overview'],player)
        rejected=list(path.glob('cinema*/rejected.json'))
        check(any(p.parent.name=='cinema03' for p in rejected),'Missing camera rejection')
        for p in rejected:
            record=read(p)
            diag=read(p.parent/'audit.json')
            prior=table(p.parent/'scene.csv')
            count=diag['diagnostics']['before_shutdown']['exceptions']
            check(record['run']==diag['run']==p.parent.name!=player['overview'] and record['accepted'] is False
                  and not (p.parent/'view.json').exists() and count>0
                  and record['ledger']==sha(p.parent/'scene.csv')
                  and record['files']['player.log']==diag['files']['player.log']
                  and sum(e['count'] for e in record['exceptions'])==count
                  and record['frames']==len(prior) and record['elapsed_s']==float(prior[-1]['seconds']),
                  'Unrecorded camera error or rejected clip reused')
            print('Excluded player',p.parent.name,count,'engine exceptions')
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

def approach_veto(folder):
    meta=read(folder/'terminals.json')
    record=read(folder/'account.json')
    check(record['end_guard'] and record['arrival_gate'],'Missing guard')
    mask=table(folder/'curb-screen.csv')
    paths=table(folder/'curb-ends.csv') if (folder/'curb-ends.csv').exists() else []
    seen=set()
    for row in paths:
        v={k:int(n) for k,n in row.items()}
        key=v['tick'],v['unit']
        check(key not in seen and key[1]>0 and v['slot']==5 and v['segment'] in (35778,5620,35006,2739)
              and v['index']+1==v['count'] and 0<v['count']<=12 and v['next']==0 and 0<=v['offset']<=255,
              'Terminal evidence')
        seen.add(key)
    n=Counter(k for k,_ in seen)
    motion={} if record['cancelled'] else {int(r['tick']):r for r in table(folder/'motion.csv') if r['due']=='1'}
    ticks=sorted(set(range(32,record['planned']+1,32))|set(motion))
    check(len(mask)==meta['scans'] and len(paths)==meta['terminal_reads'] and
          [int(v['tick']) for v in mask]==ticks,'Curb sample clock')
    expected=[0,0];blocked=[0,0];stopped=[]
    actions=table(folder/'actions.csv')
    transitions=[v for v in actions if v['old']!=v['new']]
    phase=back=step=0
    for v in mask:
        t=int(v['tick'])
        while transitions and int(transitions[0]['tick'])<t:
            a=transitions.pop(0)
            check(int(a['old'])==phase,'Curb phase order')
            phase=int(a['new'])
            if a['action']=='RETURN_WITHDRAW':back=1
        active=phase==1+back and step!=(0 if back else 416)
        count=n.pop(t,0)
        check(tuple(int(v[k]) for k in ('state','returning','step','screen','terminals','blocked'))==
              (phase,back,step,int(active),count,int(count>0)) and (not count or active) and
              0<=int(v['path_pending'])<=int(v['units'])-count,'Approach phase')
        expected[back]+=int(active)
        blocked[back]+=int(count>0)
        if t in motion:
            sample=motion[t]
            check(int(sample['pending'])==count+int(v['path_pending']) and sample['units']==v['units'] and
                  (not count or sample['after']==sample['before']),'Terminal veto ignored')
            step=int(sample['after'])
            if count:stopped.append(t)
    check(not n and (expected,blocked,stopped)==(meta['screened'],meta['blocked'],meta['stopped_when_due']),
          'Approach readback')
    print(f"Terminal checks   {folder.name}   {sum(blocked)} blocks / {sum(expected)} applicable reads")

def rail_motion(folder):
    proof=read(folder/'verification.json')
    rail=read(folder/'rail.json')
    check(rail==proof['rail'],'Rail audit mismatch')
    geometry=rail['geometry']
    check(geometry['shift_m'] in (4,5,6) and [geometry[k] for k in ('links','step_count','span_m')]==[136,416,272],'Rail geometry')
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

def parking(folder):
    status=read(folder/'parking.json')
    actions={int(v['tick']):v for v in table(folder/'actions.csv') if v['old']!=v['new']}
    old={}
    closed=set()
    for r in table(folder/'parked_slots.csv'):
        delay=int(r['offset'])
        t=int(r['tick'])-delay
        key=t,delay
        check(t in actions and delay in (0,1,32) and key not in closed,'Parking clock')
        check(r['state']==actions[t]['new' if delay else 'old'],'Parking timing')
        slots=old.setdefault(key,{})
        if int(r['id'])==0:
            check(len(slots)==int(r['count']),'Incomplete parked census')
            closed.add(key)
            continue
        identity=tuple(int(r[k]) for k in ('id','model','owner'))
        check(identity[0]>0 and not any(x[0]==identity[0] for x in slots),'Repeated parked slot')
        slots[identity]=tuple(float(r[k]) for k in 'xyz')
    check(closed=={(t,d) for t in actions for d in (0,1,32)},'Parking snapshots')
    lost=added=moved=before=0
    changed=table(folder/'parked_changes.csv')
    check(len(changed)==len(actions)*2,'Parking table coverage')
    for t in actions:
        original=old[t,0]
        before+=len(original)
        for delay in (1,32):
            current=old[t,delay]
            matched=original.keys() & current.keys()
            shifts=[math.dist(original[k],current[k]) for k in matched]
            delta=[len(original),len(current),len(matched),len(original)-len(matched),len(current)-len(matched),sum(x>.1 for x in shifts)]
            rec,=[r for r in changed if int(r['tick'])==t and int(r['offset'])==delay]
            check(rec['event']==actions[t]['action'] and
                [int(rec[k]) for k in ('initial','current','retained','lost','new','moved_10cm')]==delta,'Parking reconciliation')
            near(max(shifts,default=0),rec['max_shift_m'])
            if delay==1:
                lost+=delta[3]
                added+=delta[4]
                moved+=delta[5]
    check(status==dict(changes=len(actions),baseline_observations=before,lost_next_tick=lost,
        added_next_tick=added,moved_next_tick=moved,verified=bool(before and len(actions)==6 and not(lost or moved))),
        'Parking outcome')
    print(f"{folder.name}   {before} parked observations   lost {lost}   shifted {moved} at next tick")

def cancelled(folder):
    import gzip,io
    record=read(folder/'account.json')
    proof=read(folder/'cancelled_rail.json')
    check(record['cancelled']==proof['cancelled'] and record['planned']==proof['checked_ticks'] and
          record['cancelled']-record['withdrawn']==proof['closed_ticks'] and
          not (record['opened'] or record['restored'] or proof['movement_ticks'] or proof['verified_exchange'])
          and record['screen_result']=='cancelled' and record['original_at_end'],'Invalid cancelled rail test')
    raw=gzip.decompress((folder/'cancelled.csv.gz').read_bytes())
    check(hashlib.sha256(raw).hexdigest()==proof['raw_ledger']==read(folder/'audit.json')['files']['rail.csv'],
          'Cancelled motion source')
    total=hits=due=boxes=0
    for row in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
        total+=1
        r={k:int(v) for k,v in row.items()}
        check(r['tick']==total and r['state']==int(record['withdrawn']<total<=record['cancelled']) and
              r['before']==r['after']==r['returning']==0,'Unrecorded movement')
        due+=r['due'];hits+=r['contacts'];boxes+=r['boxes']
    check((total,hits,due,boxes)==(record['planned'],record['rail_contacts'],proof['due_ticks'],proof['body']['boxes'])
          and hits==proof['body']['contacts'],'Cancelled trial totals')
    print('Cancelled rail',folder.name,total,'ticks,',proof['closed_ticks'],'closed,',hits,'body overlaps')


def rails():
    folders=[p.parent for p in sorted((E/'street').glob('*/rail.json')) if (p.parent/'verification.json').exists()]
    check(folders,'Missing rail evidence')
    for p in folders:
        rail_motion(p)
        if read(p/'account.json').get('end_guard'):approach_veto(p)
    for file in sorted((E/'street').glob('*/cancelled_rail.json')):
        cancelled(file.parent)
        if read(file.parent/'account.json').get('end_guard'):approach_veto(file.parent)
    for file in sorted((E/'street').glob('*/parking.json')):parking(file.parent)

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
    legacy=path/'previous'
    if (legacy/'probe.json').exists():
        dev=read(legacy/'probe.json')
        for k in ('sound.csv','notices.csv','isolation.csv'):
            check(sha(legacy/k)==dev['verified_files'][k],'Archived development log '+k)
        sound=table(legacy/'sound.csv')
        watch=table(legacy/'isolation.csv')
        check(all(r['pid']==str(dev['pid']) for r in sound+watch) and
              len(watch)==dev['desktop']['checks'] and all(r['interactive_windows']==r['foreground']=='0' for r in watch),
              'Development desktop')
        reads=[r for r in sound if r['action'] in ('attach','reapply','sample')]
        i,=[i for i,r in enumerate(sound) if r['action']=='process_exit']
        check(not any('error' in r['action'] for r in sound) and sound[-1]['action']=='end' and
              all(r['muted']=='1' for r in reads) and len(reads)==dev['mute']['checks'] and i==len(reads),
              'Development session lifetime')
        attached={r['session']:(r['original_muted'],r['session_level']) for r in reads if r['action']=='attach'}
        restored={r['session']:(r['muted'],r['session_level']) for r in sound[i+1:] if r['action']=='restore'}
        check(attached and attached==restored and len(restored)==len(sound)-2-i==dev['mute']['restored'] and
              dev['save_metadata']=='unchanged' and dev['ticks']==512 and dev['samples']==65,'Development session restore')
        print(f"Historical probe   {len(watch)} window checks   {len(reads)} audio checks   {len(restored)} restores")

def cameras():
    sys.path.insert(0,str(CITY/'checks'))
    from camera_replay import verify
    path=E/'eyes'
    verify(path)
    from depth_ledger import verify as audit_depth
    from slow_labels import audit as check_slow
    from layout_ledger import verify as check_layouts
    check_layouts(E/'siting/layouts')
    from axis_audit import verify as verify_curves
    verify_curves(CITY)
    from instant_ledger import verify as instant_check
    for proof in sorted((E/'depth').glob('*/summary.json')):
        audit_depth(proof.parent)
        check_slow(proof.parent)
        instant_check(proof.parent)
        errors=[r for r in table(proof.parent/'frames.csv') if int(r['stock_delta'])!=0]
        if errors:
            sample=sorted(errors,key=lambda x:(-int(x['ground']),int(x['site']),int(x['index'])))[0]
            picture=read(proof.parent/'mismatch.json')
            source,=[r for r in read(proof)['cameras'] if r['site']==int(sample['site'])]
            check(sample==picture['sample'] and source['rgb']==picture['source'] and
                  sha(proof.parent/'mismatch.png')==picture['png'],'Wrong image example')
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

def replay_pressures(records,opportunities,views):
    index={}
    for r in records:
        key=int(r['end']),int(r['site'])
        check(key not in index,'Duplicate pressure')
        if r.get('available','1')=='1':
            pair=(float(r['pressure_f']),float(r['pressure_b']))
            check(all(0<=v and math.isfinite(v) for v in pair),'Invalid pressure')
            index[key]=pair
        else:
            check(r['available']=='0' and not (r['pressure_f'] or r['pressure_b']),'Stale pressure')
            index[key]=None
    check(set(index)=={(t,k) for t in opportunities for k in views},'Timing and station count')
    def simulate(indices):
        for t in opportunities:
            items=[index[t,i] for i in indices]
            if None in items:
                yield None
                continue
            x,y=[math.fsum(r)/len(items) for r in zip(*items)]
            if max(x,y)<3 or abs(x-y)<2 or abs(x-y)<.22*max(.001,x+y):
                yield 0
            else:yield 1 if x>y else -1
    return simulate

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
        times=list(range(data['begin_exclusive']+384,data['end']+1,128))
        check([int(v['end']) for v in windows]==times,'Advisory timeline')
        actual=replay_pressures(evidence('reference'),times,(0,1,3,4))
        simulated=replay_pressures(evidence('rgb'),times,range(5))
        truth=[int(v['ref']) for v in windows]
        check(truth==list(actual((0,1,3,4))),'Reference votes')
        order={}
        for row in scores:
            group=tuple(map(int,row['slots'].split()))
            check(len(group)==int(row['budget']) and group not in order,'Invalid site set')
            key='slots_'+row['slots'].replace(' ','')
            rgb=[int(w[key]) if w[key] else None for w in windows]
            check(row['selected']==str(int(row['slots'].split()==list(map(str,data['selected']['0'])))),'Choice')
            joint=Counter(zip(truth,rgb))
            check(rgb==list(simulated(group)),'Image votes')
            support=Counter(truth)
            avg=sum(Fraction(joint[k,k],n) for k,n in support.items())/len(support)
            near(avg*100,row['balanced_pct'],.000051)
            order[group]=(-avg,int(row['reverse']),int(row['false_action']),len(group),group)
            check(str(avg)==row['exact'] and int(row['correct_active'])==joint[1,1]+joint[-1,-1] and
                int(row['active'])==support[1]+support[-1],'Active vote counts')
            check(joint[-1,1]+joint[1,-1]==int(row['reverse']) and
                  joint[0,1]+joint[0,-1]==int(row['false_action']) and
                  sum(x==y for x,y in zip(truth,rgb))==int(row['agreement']) and
                  rgb.count(None)==int(row['missing']),'Vote confusion')
        for row in budgets:
            eligible=[x for x in scores if x['budget']==row['budget']]
            near(fmean(float(x['balanced_pct']) for x in eligible),row['random_balanced_pct'],.000051)
        check(set(order)=={s for n in range(1,6) for s in combinations(range(5),n)},'Missing configurations')
        if data is training:
            selected={str(k):list(min((s for s in order if not k or len(s)==k),key=order.get)) for k in range(6)}
            check(selected==training['selected'],'Ranking or tie rule changed')
        item,=[v for v in scores if v['selected']=='1']
        print(f"{data['run']}   slots {item['slots']}   {item['agreement']} of {len(windows)} correct   active {item['active']}   false {item['false_action']}   missing {item['missing']}")
    verify_repeat(folder,training,test)
    verify_horizons(folder,training,test)

def verify_repeat(folder,train,test):
    report=read(folder/'early_repeat.json')
    retry=read(folder/'reload.json')
    check(retry['scored']==report['run']==test['run'] and report['selected']==test['selected']['0'] and
          report['frozen']==test['frozen'] and report['primary']==sha(folder/'holdout.json') and
          retry['failed'] not in (train['run'],test['run']) and retry['scored_ticks']==12288,'Reload mismatch')
    for side in ('votes','scores'):
        check(report[side]==sha(folder/('early_repeat_'+side+'.csv')),'Changed early repeat')
    early=table(folder/'early_repeat_votes.csv')
    old=table(folder/(train['run']+'_votes.csv'))
    scores=table(folder/'early_repeat_scores.csv')
    check(len(scores)==31 and len(early)==len(old)==94 and all(
       a['end']==b['end'] and a['first_ref']==b['ref'] for a,b in zip(early,old)),'Early window coverage')
    record,=[r for r in scores if r['selected']=='1']
    key='slots_'+''.join(str(k) for k in report['selected'])
    actual=[int(r['ref']) for r in early]
    observed=[int(r[key]) if r[key] else None for r in early]
    for metric,value in dict(active=94-actual.count(0),missing=observed.count(None),
            correct_active=sum(x==y and x!=0 for x,y in zip(actual,observed)),
            agreement=sum(x==y for x,y in zip(actual,observed)),
            false_action=sum(x==0 and y in (-1,1) for x,y in zip(actual,observed))).items():
        check(value==report['results'][metric]==int(record[metric]),'Early repeat '+metric)
    print(f"Early period in new load   {record['correct_active']} of {record['active']} active   {record['false_action']} false")

def verify_horizons(folder,train,test):
    results=table(folder/'horizons.csv')
    check(len(results)==14,'Duration comparison')
    for trial in (train,test):
        name=trial['run']
        choices=table(folder/(name+'_votes.csv'))
        actual=[int(q['ref']) for q in choices]
        events=[]
        for i,value in enumerate(actual):
            if value and (i==0 or value!=actual[i-1]):events.append([])
            if value:events[-1].append(i)
        for policy,key in [('neutral',None),('ends','slots_01'),('all','slots_01234'),
                           ('selected','slots_'+''.join(map(str,trial['selected']['0'])))]:
            raw=[(int(x[key]) if x[key] else None) if key else 0 for x in choices]
            for k in ([1,2] if key else [1]):
                row,=[r for r in results if r['run']==name and r['views']==policy and int(r['persistence'])==k]
                calls=raw if k==1 else [None if x is None else x if i and raw[i-1]==x else 0 for i,x in enumerate(raw)]
                measured=dict(active=sum(x!=0 for x in actual),calls=sum(x in (-1,1) for x in calls),
                    missing=calls.count(None),correct_active=sum(a==b and a!=0 for a,b in zip(actual,calls)),
                    reverse=sum(a==-b for a,b in zip(actual,calls) if a and b),
                    false_action=sum(not a and b in (-1,1) for a,b in zip(actual,calls)),
                    all_correct=sum(a==b for a,b in zip(actual,calls)),episodes=len(events),
                    observed_max_ticks=max([0]+[len(s)*128 for s in events]))
                check(all(int(row[tag])==n for tag,n in measured.items()),'Duration accounting')

def verify_spells():
    folder=E/'siting'
    values=table(folder/'wait_bins.csv')
    records=table(folder/'spells.csv')
    result=table(folder/'persistence.csv')
    check(len(result)==70 and len(records)==140 and len(values)==4480,'Road census size')
    def longest(bits):
        maximum=run=0
        for x in bits:
            run=run+256 if x else 0
            maximum=max(run,maximum)
        return maximum
    groups={};lengths={}
    for r in values:groups.setdefault((r['run'],r['site'],r['direction']),[]).append(r)
    for s in records:
        key=s['run'],s['site'],s['direction']
        a=groups.pop(key)
        check([int(v['end']) for v in a]==list(range(256,8193,256)),'Road bin clock')
        delta=[int(v['near'])-int(v['opposed_near']) for v in a]
        enough=[int(v['onward'])>=8 and 100*int(v['onward_near'])<=35*int(v['onward']) for v in a]
        check(all(32*float(v['margin'])==n and
             v['receiver']==(str(int(good)) if int(v['onward'])>=8 else '') for v,n,good in zip(a,delta,enough)),'Downstream gate')
        measured=dict(positive=longest(x>0 for x in delta),one=longest(x>=32 for x in delta),
                      two=longest(x>=64 for x in delta),one_with_receiver=longest(
                          q and x>=32 for x,q in zip(delta,enough)))
        check(all(int(s[k])==v for k,v in measured.items()),'Wait duration')
        lengths[key]=measured
    for r in result:
        v=[lengths.pop((name,r['site'],r['direction'])) for name in ('quietB','quietC')]
        check(all(int(r[k+'_both'])==min(a[k] for a in v) for k in v[0]),'Wait repeat')
    check(not lengths and not groups,'Unpaired site')
    print('Untreated road screen   70 directions   longest repeated excess with receiver',
          max(int(r['one_with_receiver_both']) for r in result),'ticks')

def followup():
    folder=E/'siting/controls'
    meta=read(folder/'audit.json')
    check(sha(CITY/'plan/streets.csv')==meta['chains'] and sha(CITY/'plan/followup.md')==meta['definition'],'Changed screen')
    check(set(meta['files'])=={'durations.csv','roads.csv','periods.csv','histories.csv'} and
          all(sha(folder/key)==val for key,val in meta['files'].items()),'Control evidence')
    trial=table(E/'street/study.csv')
    runs=[v['control'] for v in trial]
    times={v['run']:int(v['start_to_open']) for v in table(E/'street/exchange_times.csv') if v['run'] in {x['trial'] for x in trial}}
    levels=sorted(t+768 for t in times.values())
    check(len(times)==len(runs)==3 and times==meta['times'] and levels==meta['levels'] and
          meta['period']==256 and meta['bins']==128,'Opening scale')
    def spans(bits):
        prior=False;series=[]
        for i,b in enumerate(list(bits)+[False]):
            if b and not prior:start=i*256
            elif not b and prior:series.append((start,i*256))
            prior=b
        return series
    histories={};observed={};labels={};bits={};periods=[]
    for row in table(folder/'histories.csv'):
        histories.setdefault((row['run'],row['site'],row['direction']),[]).append(row)
    check(len(histories)==210,'Control road coverage')
    for info in table(folder/'roads.csv'):
        k=info['run'],info['site'],info['direction']
        labels[k]=[info[x] for x in ('origin','destination','screen','legs')]
        readings=histories.pop(k)
        check([int(v['end']) for v in readings]==list(range(256,32769,256)),'Observation clock')
        mask=[]
        for v in readings:
            for numer,denom in (('near','cars'),('opposed_near','opposed'),('onward_near','onward')):
                check(0<=int(v[numer])<=int(v[denom]),'Invalid excess')
            delta=int(v['near'])-int(v['opposed_near'])
            n=int(v['onward'])
            spare=100*int(v['onward_near'])<=35*n
            check(32*float(v['margin'])==delta and v['receiver']==(str(int(spare)) if n>=8 else ''),'Receiving check')
            mask.append(delta>=32 and n>=8 and spare)
        bits[k]=mask
        intervals=spans(mask)
        observed[k]=max([b-a for a,b in intervals],default=0)
        check(observed[k]==int(info['one_with_receiver']),'Longest excess')
        periods.extend([(*k,a,b,b-a,int(a==0),int(b==32768)) for a,b in intervals])
    audit=[tuple(row[k] for k in ('run','site','direction'))+tuple(int(row[k]) for k in
           ('start_exclusive','end','ticks','left_censored','right_censored')) for row in table(folder/'periods.csv')]
    check(sorted(periods)==sorted(audit) and not histories,'Spell boundaries')
    summary=table(folder/'durations.csv')
    for v in summary:
        keys=[(r,v['site'],v['direction']) for r in runs]
        maxima=[observed.pop(k) for k in keys]
        aligned=spans(all(row) for row in zip(*(bits[k] for k in keys)))
        check(all(labels[k]==[v[name] for name in ('origin','destination','screen','legs')] for k in keys) and
              maxima==[int(v[k]) for k in runs] and int(v['common_scale'])==min(maxima) and
              int(v['synchronous'])==max([b-a for a,b in aligned],default=0) and
              [int(v[k]) for k in ('min_wait','median_wait','max_wait')]==[int(min(maxima)>=x) for x in levels],
              'Control duration or time scale')
    check(len(summary)==70 and not observed,'Incomplete control table')
    def peak(x):
        return max(int(v['common_scale']) for v in x)
    print('Repeated demand   all / screened / trial',peak(summary),peak(v for v in summary if v['screen']=='test'),
          peak(v for v in summary if v['site']=='3'),'ticks   shortest planning horizon',levels[0])

def inspect_rejection(clip):
    options=(E/'film').glob('*/inspection.json')
    h=sha(clip)
    receipt,=[p for p in options if read(p)['video_sha256']==h]
    m=read(receipt)
    folder=receipt.parent
    street=E/'street'/folder.name
    proof=read(street/'verification.json')
    raw=read(folder/'film.json')
    require_index=folder/'inspection_frames.csv'
    check(m['purpose']=='rejected-static-envelope-v1' and m['run']==folder.name and
          sha(require_index)==m['index'] and sha(street/'verification.json')==m['proof'] and
          raw['digest']==m['source_sha256'] and not raw['partial'] and not proof['mechanism_verified'],
          'Rejected film provenance')
    check(proof['rail']['movement']['on_ticks']==832 and proof['rail']['body']['contact_while_advancing']==0 and
          proof['vehicles']['borrowed']['linked']>0,'Invalid separate inspection')
    hits=table(street/'rail_contacts.csv')
    source=table(require_index)
    check(len(source)==m['decoded'] and len(hits)==m['episodes'] and len(hits)>0 and
          sum(int(r['samples']) for r in hits)==proof['rail']['body']['contacts'] and
          all(int(r['advancing'])==0 for r in hits),'Incomplete diagnostic index')
    check(all(i==int(r['frame']) and 0<=int(r['source_frame'])<raw['frames'] for i,r in enumerate(source)) and
          all((float(a['tick'])<float(b['tick']) and int(a['source_frame'])<int(b['source_frame']))
          for a,b in zip(source,source[1:])),'Diagnostic film order')
    flags={i for i,r in enumerate(source) if int(r['flag'])==1}
    want=set()
    for event in hits:
        begin,end=int(event['begin']),int(event['end'])
        show={i for i,x in enumerate(source) if begin<=float(x['tick'])<end+1}
        check(end-begin+1==int(event['samples']) and show,'Missing static event')
        want.update(show)
    check(all(r['flag'] in ('0','1') for r in source) and flags==want and len(flags)==m['frames_with_flag'],
          'Incident marking mismatch')
    print(f"Rejected film   {len(hits)} episodes   {len(flags)} marked frames   excluded from playback evidence")

def full_recording(view,player,movie):
    checksum=sha(movie)
    item,=[p for p in view.glob('*/video.json') if read(p)['video_sha256']==checksum]
    clip=read(item)
    info=read(item.parent/'view.json')
    reference=read(view/player['overview']/'view.json')
    seq=table(item.parent/'images.csv')
    verify=clip['full']
    total=reference['totals']
    check(clip['run']==info['run']==item.parent.name and info['rehearsed_transport'] and
          info['anchor']==verify['clock']==32768 and info['totals']==total and
          verify['sources']==info['sources']==[player['control'],player['trial']] and
          verify['overview']==info['overview']==reference['overview'] and
          verify['direction_table']==reference['directions']['file']==info['directions']['file'],
          'Whole-recording alignment')
    check(clip['capture']==sha(item.parent/'view.json') and clip['frames']==sha(item.parent/'images.csv')
          and info['whole_map']==reference['whole_map'] and info['matched_checks']==64 and
          info['max_position_m']<=.03 and info['max_aim_delta']<=.0002 and info['max_outside']==0,
          'Camera coverage')
    check(len(seq)==info['renders']==clip['decoded']==verify['display_checks']==576 and verify['bar_checks']==192 and
          verify['min_tab_gap']>30 and verify['max_direction_error']<4 and clip['max_frame_mean_error']<8 and
          clip['fps']==24 and clip['seconds']==24 and clip['anchors']==list(range(72,576,96)),'Full clip quality')
    check(len({r['background_frame'] for r in seq})==1 and
          all(int(r['tick'])==verify['clock'] and int(r['source_frame'])==total['frame'] and
              int(r['image'])==i and int(r['run'])==i//96%3 and int(r['zoom'])==i//288 and
              r['unity']==r['overlay_frame'] and (not i or int(seq[i-1]['unity'])<int(r['unity']))
              for i,r in enumerate(seq)),'Full clip timeline')
    print('Full comparison   576 decoded frames   64 matched views   32,768-tick interval')

def refusal_record(movie):
    path,=[p for p in (E/'film').glob('*/refusal.json') if read(p)['sha256']==sha(movie)]
    metadata=read(path)
    parent=read(path.parent/'cancelled.json')
    clips=table(path.parent/'refusal_frames.csv')
    control=read(E/'street'/path.parent.name/'account.json')
    check(metadata['original']==parent['digest'] and metadata['run']==path.parent.name and
          sha(path.parent/'refusal_frames.csv')==metadata['frames'] and
          len(clips)==metadata['decoded']==metadata['seconds']*parent['fps'] and metadata['max_error']<6,
          'Refusal reel mismatch')
    expected=[('ASK',control['request']),('WITHDRAW',control['withdrawn']),
              ('CURB',read(E/'street'/path.parent.name/'terminal_matches.json')['summary']['farthest']['tick']),
              ('BODY',read(E/'street'/path.parent.name/'cancelled_rail.json')['body']['closest_tick']),
              ('CANCEL_SAME_DIRECTION',control['cancelled'])]
    cues=metadata['chapters']
    check([(x['event'],x['tick']) for x in cues]==expected and not control['opened'] and
          [int(c['source']) for c in clips]==[i for x in cues for i in range(x['source_begin'],x['source_end'])],
          'Invalid refusal sections')
    check([int(c['frame']) for c in clips]==list(range(len(clips))) and
          all(int(c['state']) in (0,1) for c in clips) and all(float(a['tick'])<float(b['tick'])
              for a,b in zip(clips,clips[1:])) and clips[-1]['displayed']=='CANCEL_SAME_DIRECTION',
          'Invalid refusal frame order')
    for item in cues:
        k=item['frame']
        check(float(clips[k-1]['tick'])<item['tick']<=float(clips[k]['tick']),'Refusal chapter clock')
    print('Refusal reel  ',metadata['run'],len(clips),'frames, chronological, no loan')


def media(player):
    view=E/'view'
    for name,label in (('clip01','AA'),(player['clip'],'AB')):
        check(sha(OUT/f'Tidal-City-{label}.mp4')==read(view/name/'video.json')['video_sha256'],'Replay video '+label)
    screen=read(view/player['overview']/'view.json')
    for index,suffix in ((2,'Overview'),(5,'Corridor')):
        ref,=[r for r in screen['stills'] if r['name']==f'view-{index}.png']
        check(sha(OUT/f'Tidal-City-{suffix}.png')==ref['sha'],'Full-run picture '+suffix)
    full=OUT/'Tidal-City-Review.mp4'
    if full.exists():full_recording(view,player,full)
    cycle=OUT/'Tidal-City-Cycle.mp4'
    if cycle.exists():
        import cycle_ledger
        cycle_ledger.validate(view,cycle,player)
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
    denied=OUT/'Tidal-City-Refusal.mp4'
    if denied.exists():refusal_record(denied)
    diagnostic=OUT/'Tidal-City-Inspection.mp4'
    if diagnostic.exists():inspect_rejection(diagnostic)
    print("A/A and A/B video checksums match")

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--media',action='store_true',help='Also check the locally encoded clips')
    options=cli.parse_args()
    attempt_register()
    choice=results()
    release()
    clearance()
    verify_spells()
    followup()
    viewer=playback(choice)
    rails()
    sys.path.insert(0,str(CITY/'checks'))
    import film_clock
    film_clock.validate(E)
    import fixture_ledger
    fixture_ledger.verify(E)
    import lamp_ledger
    lamp_ledger.verify(E)
    import section_ledger
    section_ledger.verify(E)
    import incident_ledger
    incident_ledger.verify(E)
    import access_summary
    access_summary.verify_page()
    isolation()
    cameras()
    sparse()
    sys.path.insert(0,str(CITY/'view'))
    import passage
    positions=passage.make(table(E/'film/railF2/frame_map.csv'),E)
    check(positions['counts']==[98,94,88] and positions['focus']==657 and
          positions['active']['657']==[39984,165.2,159.2,146.2],'Position labels')
    print('Street tracks  280 matched samples, three cars on one section at 32.85 s.')
    if options.media:
        import network_ledger
        network_ledger.verify(E/'siting/layouts')
        media(viewer)
        import theatre
        check(theatre.TARGET.read_bytes()==theatre.render().encode('utf8'),'Offline chapter index')
        print('Review page    Four films, chapter index and data labels verified.')
    print('Summary ledgers verified. Raw source audits require the original game recordings.')
