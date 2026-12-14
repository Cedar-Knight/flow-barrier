"""Check the ancillary sessions independently of the 75 registered comparisons.

Use --local on the original machine to check the actual media and release ZIP.
An extracted evidence copy contains certified digests plus the numerical
records, without proprietary game data or the runtime package.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from math import isclose, isfinite
from statistics import mean
from pathlib import Path
import csv
import json
import zipfile
from replicate import (HERE,ROOT,DATA,read,rows,ints,close,fingerprint,check_pair,ensure)
from ballots import feed,run_case

OUT=HERE/'evidence/acceptance.json'
CITY=HERE.parent/'vision'
SPEED=CITY/'evidence/timing'
RELEASE={
    'TidalSight':'6fa7fa524742a445191b0cd752d7ab51b6d56ef0fc99426490e61699e8a8b012',
    'TidalShow':'517eaaf9c60bc96ab256d148ed038fe231b602269be18c7972904bc01cf294ca',
    'TidalBarrier':'af724db12f66ba0183355acd1cbed9c8809b7c5e5f51e1a7f3e3d249559b50f6',
    'profile':'c5f0db7ae3c412455aa7967af42bc12a26784c08034bc589ba349e1bc2fb2d6f',
    'zip':'22d70a7afa6989d249163467c324b68472a154233517af32901801f67e9cc4a9'}
LABELS={'fault':'interfaceV3','blackout':'blackout','am':'dawn','pm':'dusk',
        'portable':'retailEye','project':'retailCpu'}


def location(tag):
    f=DATA/tag
    if (f/'verified.json').is_file():return f
    one,=[a.parent for a in f.glob('*/verified.json')]
    return one


def warm():
    manifest=read(SPEED/'speed.json')
    lock=read(CITY/'locked.json')
    ensure(manifest['script']==fingerprint(CITY/'paired_speed.py') and
           manifest['lock']==fingerprint(CITY/'locked.json') and
           manifest['metrics']==fingerprint(SPEED/'paired-speed.csv'),'timing provenance')
    by=defaultdict(list)
    for r in rows(SPEED/'paired-speed.csv'):
        ensure(r['clip'] in {f'garden{n:02d}' for n in range(1,6)},'non-development image')
        detect,track,wall,cpu=[float(r[k+'_ms']) for k in ('detect','track','wall','process')]
        ensure(min(detect,track,wall)>0 and cpu>=0 and all(map(isfinite,(detect,track,wall,cpu))),'timing')
        close(wall,detect+track,'clock split')
        by[r['method']].append(r)
    ensure(set(by)=={'nano','cpu','npu'},'device selection')
    reference=None
    positions=defaultdict(set)
    for key,rs in by.items():
        identity={(r['clip'],int(r['block']),int(r['frame'])) for r in rs}
        if reference is None:reference=identity
        for r in rs:
            tag=r['clip'],int(r['frame'])
            positions[tag].add(int(r['order']))
        ensure(len(rs)==len(identity)==720 and len(positions)==720 and identity==reference,'timing images')
        ensure(Counter(int(r['order']) for r in rs)=={0:240,1:240,2:240},'timing order')
        q=manifest['variants'][key]
        model='nano' if key=='nano' else lock['choice']
        ensure(q['frames']==720 and q['weights']==lock['candidates'][model]['weights'],'wrong weights')
        for code,field in zip(('detect','track','wall','process'),('detect','aggregate','total','process_cpu')):
            arr=sorted(float(r[code+'_ms']) for r in rs)
            close(mean(arr),q[field]['mean'],'timing mean')
            for p in (50,95):
                x=(len(arr)-1)*p/100
                a=int(x)
                close(arr[a]+(arr[a+1]-arr[a])*(x-a),q[field]['p'+str(p)],'timing percentile')
    ensure(all(sorted(s)==[0,1,2] for s in positions.values()),'methods did not rotate')
    return dict(warm_per_device=len(positions),calls=sum(map(len,by.values())),metadata=fingerprint(SPEED/'speed.json'))


def record(base,r):
    folder=base/f"run-{r['number']:02d}-{r['profile']}"
    for f,k in r['files'].items():ensure(fingerprint(folder/(f+'.csv'))==k,'changed trace '+f)
    a=check_pair(folder,r['profile'])
    ensure((a['n'],a['tape'],a['before'],a['after'],a['switches'],a['uses'],a['lost'])==
           (r['trips_per_arm'],r['tape'],r['base_frames'],r['active_frames'],r['swaps'],r['borrowed'],r['lost']),
           'unreconciled trip or transfer')
    close(1-a['after']/a['before'],r['saving'],'saving')
    ensure(r['completed']==a['n']*2 and r['seed']==3917 and r['sites']==1 and r['slot']==2,'unexpected demo')
    table=rows(folder/'changes.csv')
    ensure([list(ints(c,'old new closed empty inverted opened')) for c in table]==r['loans'],'actuation table')
    if table:
        first=3 if r['profile']=='Morning' else 1
        ensure([int(t['new']) for t in table]==[first,2] and a['uses']>0,'unobserved loan')
    readings=rows(folder/'interlock.csv')
    problem=[int(a['t']) for a in readings if a['stage']=='unknown']
    count=0
    for a in readings:
        t,m,is_clear=ints(a,'t physical confirmed')
        ensure((m<0)==(a['stage']=='unknown'),'unknown status')
        if m<0:ensure(not is_clear,'blind movement')
        if is_clear:
            ensure(m==0 and a['registered']=='0','empty lane')
            count+=1
    series,metrics=run_case(base,{'profile':r['profile'],'size':1},{'slot':2},r['number'],feed(base),r)
    item={k:r[k] for k in ('number','profile','completed','seed','steps','packets','valid_rgb','usable',
                            'swaps','borrowed','loans','saving','peak_before','peak_after','tape')}
    item.update(missing=len(problem),clear_samples=count,decision_ticks=len(series),fresh=metrics['fresh'])
    if r['interruption']:
        clean=int(table[0]['empty'])
        ensure(problem==list(range(clean-97,clean-1)),'gap or restart')
        by={int(a['t']):a for a in readings}
        ensure(all(by[t]['stage']=='observe' and by[t]['confirmed']=='0' and by[t]['physical']=='0'
                   for t in (problem[0]-1,clean-1)) and by[clean]['stage']=='move','stale clearance credit')
        item.update(first_unknown=problem[0],last_unknown=problem[-1],confirmed=clean)
    else:ensure(not problem,'unexpected clearance gap')
    if r['blackout']:
        ensure(not table and not r['valid_rgb'] and not r['usable'] and r['packets']>0,'blackout result')
        ensure(all(t[1]==t[4]==t[5]==2 and not t[3] for t in series),'blackout command')
        ensure(all(float(a['model_ms'])==-1 and a['boxes']=='0' for a in rows(base/'optical.csv')),'hidden frame')
    else:ensure(r['valid_rgb']>0 and r['usable']>0,'no real readings')
    return item


def session(label,tag):
    base=location(tag)
    tested=read(base/'verified.json')[base.name]
    ensure(tested['optical']==fingerprint(base/'optical.csv'),'camera log')
    r,=tested['rounds']
    ensure(tested['cancelled']==([1] if label=='fault' else []),'interruption run')
    ensure(r['interruption']==(label=='fault') and r['blackout']==(label=='blackout'),'injection marker')
    ensure(r['profile']==('Evening' if label in ('pm','portable') else 'Morning'),'direction')
    item=record(base,r)
    item.update(verified=fingerprint(base/'verified.json'),session=tag,folder=base.name,cancelled=tested['cancelled'])
    if label=='fault':
        lost=base/'run-01-Morning'
        ensure(lost.is_dir() and not (lost/'result.csv').exists() and (base/'exercise.txt').is_file(),'replay experiment')
        ensure(r['number']==2 and item['missing']==96 and r['swaps']==2,'no valid interrupted phase')
        item['cancelled_motion_rows']=len(rows(lost/'motion.csv'))
        ensure(item['cancelled_motion_rows']>0,'replay was not in motion')
    if label in ('am','pm'):ensure(item['swaps']==2,'film did not change direction')
    if label in ('project','portable'):
        proof=read(base/'retail.json')
        profile=read(base/'profile.json')
        ensure(proof['assessment'].lower()==item['verified'] and proof['options'].lower()==RELEASE['profile']
               ==fingerprint(base/'profile.json'),'release files')
        ensure(profile['files']['TidalSight.dll']==RELEASE['TidalSight'] and
               profile['files']['camera/lens.onnx']==read(HERE/'matrix.json')['model_sha'],'release model')
        ensure(proof['scene']==r['profile'] and proof['project']==(label=='project') and proof['verified_files'],'launcher')
        ensure(proof['device'] in ('cpu','npu') and (label!='project' or proof['device']=='cpu'),'processor')
        ensure(all(proof[k].lower()==RELEASE[k] for k in ('TidalSight','TidalShow','TidalBarrier')),'changed build')
        item.update(device=proof['device'],signed=fingerprint(base/'retail.json'))
    else:
        proof=read(base/'unchanged.json')
        ensure(all(proof[k].lower()==RELEASE[k] for k in ('TidalShow','TidalBarrier')),'baseline')
        item['signed']=fingerprint(base/'unchanged.json')
    item.update(save_files=proof['save_files'],save_metadata=proof['save_metadata'])
    return item


def movie(sessions,local):
    movie=read(DATA/'movie/movie.json')
    player=read(DATA/'movie/player.json')
    qa=read(DATA/'viewer/results.json')
    count=movie['decoded']
    ensure(count==player['frames']==qa['total'] and movie['fps']==30 and
           abs(count/30-qa['duration'])<.05 and player['video']==movie['clip_sha256'],'movie clock')
    ensure(qa['offline'] and qa['seek']==qa['missing']=='pass' and not qa['errors'] and
           qa['steps']==20 and qa['numberOfWidths']==8,'viewer test')
    ensure(len(movie['chapters'])==22 and len(movie['sources'])==len(player['scenes'])==2,'scene count')
    if local:
        ensure(player['video']==fingerprint(ROOT/'output/Tidal-Vision.mp4') and
               player['player']==fingerprint(ROOT/'output/Tidal-Vision.html'),'video pairing')
    offset=0;images=0;source_phases=[]
    for idx,label in enumerate(('am','pm')):
        item=sessions[label];name=item['session'];path=DATA/name
        source=movie['sources'][idx]
        scene=player['scenes'][idx]
        ensure(scene['source']==source['session']==name and source['table_sha256']==fingerprint(path/'frames.csv'),
               'film data changed')
        ensure(scene['fromFrame']==offset and scene['toFrame']==offset+source['frames'],'boundary')
        rec=rows(path/'frames.csv')
        ensure(len(rec)==source['frames'] and scene['zoomFrames']>20,'image count')
        frames={r['frame']:r for r in rows(path/'optical.csv')}
        folder=path/f"run-01-{item['profile']}"
        trip=rows(folder/'trips.csv')
        drives=rows(folder/'decisions.csv')
        requests={}
        from itertools import accumulate
        for arm in ('fixed','tidal'):
            waits=Counter();done=Counter()
            for row in trip:
                if row['policy']!=arm:continue
                request,admit,finish=ints(row,'request admit finish')
                waits[request]+=1;waits[admit]-=1;done[finish]+=1
            maximum=int(rec[-1]['simulation_frame'])
            requests[arm]=[list(accumulate(a[t] for t in range(maximum+1))) for a in (waits,done)]
        unique=set();previous=-1;old_phase=None
        for i,row in enumerate(rec):
            t=int(row['simulation_frame'])
            ensure(int(row['frame'])==i and t>=previous,'presentation time')
            previous=t
            stage=row['step']
            if stage!=old_phase and stage!='Setup':source_phases.append((name,stage,offset+i,t))
            old_phase=stage
            if stage in ('Title','Setup'):
                ensure(t==0,'title before simulation')
                continue
            if t==maximum:expected='Complete'
            else:expected='Open'
            split=2
            for a,b,c,d,e,f in item['loans']:
                if c<=t<f:
                    expected='Drain' if t<d else 'Transfer' if t<e else 'Check'
                    if expected=='Transfer':
                        ensure(abs(float(row['progress'])-(t-d)/(e-d))<.000051,'articulation')
                if t>=f:split=b
            ensure(stage==expected and int(row['split'])==split,'frame and lane state')
            for arm,(waiting,finished) in requests.items():
                ensure((int(row[arm+'_wait']),int(row[arm+'_passed']))==(waiting[t],finished[t]),'film counters')
            if row['site']:
                unique.add(row['lens_frame'])
                image=frames[row['lens_frame']]
                ensure((row['lens_t'],row['offset'],row['pairs_f'],row['pairs_b'])==
                       (image['t'],image['offset'],image['pairs_f'],image['pairs_b']),'film camera label')
                ensure(row['vote_ok']==drives[t//128]['usable'],'film availability')
        ensure(len(unique)==scene['images'] and len(unique)>100,'camera refresh')
        images+=len(unique)
        ensure(sum(int(s['total_frames']) for s in scene['result'])==sum(int(s['total_frames']) for s in rows(folder/'result.csv')),
               'viewer result')
        offset+=len(rec)
    ensure(offset==count,'frames')
    ensure(source_phases==[(c['session'],c['phase'],c['start'],c['sim_frame']) for c in movie['chapters']],'chapters')
    return dict(sha256=player['video'],player=player['player'],frames=count,seconds=count/30,chapters=len(source_phases),
                distinct_previews=images,viewer=fingerprint(DATA/'viewer/results.json'),
                journal=fingerprint(DATA/'movie/movie.json'),summary=fingerprint(DATA/'movie/player.json'))


def release():
    path=ROOT/'output/Tidal-Vision.zip'
    ensure(fingerprint(path)==RELEASE['zip'],'different distribution')
    with zipfile.ZipFile(path) as z:
        ensure(len(z.namelist())==1772 and len(set(z.namelist()))==1772 and z.testzip() is None,'release archive')
    ensure(fingerprint(DATA/'sealed/TidalSight.dll')==RELEASE['TidalSight'] and
        fingerprint(DATA/'unpacked/TidalSight.dll')==RELEASE['TidalSight'],'binary mismatch')


def check_all(labels,local):
    results={name:session(name,labels[name]) for name in labels}
    ensure(len({(r['save_files'],r['save_metadata']) for r in results.values()})==1,'different save metadata')
    ensure(len({item['tape'] for item in results.values()})==2,'demo demand differences')
    for peak in ('Morning','Evening'):
        ensure(len({v['tape'] for v in results.values() if v['profile']==peak})==1,'scenario tape drift')
    if local:release()
    ensure(len(set(labels.values()))==len(labels) and set(labels.values()).isdisjoint(
           {r['name'] for r in read(HERE/'matrix.json')['jobs']}),'demo mixed with primary')
    return dict(**results,release=RELEASE,film=movie(results,local),speed=warm(),
                script=fingerprint(Path(__file__)),sources={k:fingerprint(HERE/k)
                    for k in ('ballots.py','replicate.py','verify.py','dev/ReleaseCheck.ps1')})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--local',action='store_true')
    parser.add_argument('--probe',choices=list(LABELS)+['speed','release','pilot'])
    parser.add_argument('--source',nargs=2,action='append',metavar=('KIND','FOLDER'))
    args=parser.parse_args()
    if args.write:ensure(args.local and not args.probe,'need local media and all experiments')
    labels=LABELS.copy()
    if OUT.is_file():labels={k:read(OUT)[k]['session'] for k in LABELS}
    for k,tag in args.source or []:
        ensure(k in LABELS and tag.isalnum(),'unknown case label')
        labels[k]=tag
    if args.probe:
        if args.probe=='release':
            release();print('Distribution and sealed game build verified.')
        elif args.probe=='pilot':
            folder=DATA/'eye03'
            pilot=read(folder/'verified.json')['eye03']
            print(record(folder,pilot['rounds'][0]))
        elif args.probe=='speed':print(warm())
        else:print(session(args.probe,labels[args.probe]))
        return
    report=check_all(labels,args.local)
    if args.write and not OUT.exists():
        with OUT.open('x',encoding='utf-8',newline='\n') as f:
            json.dump(report,f,indent=2,sort_keys=True,allow_nan=False)
            f.write('\n')
    ensure(read(OUT)==report,'different acceptance record')
    print('Display frames',report['film']['frames'],'missing scans',report['fault']['missing'],
          'blackout openings',report['blackout']['swaps'],'two game launches and',report['speed']['calls'],'timing calls')


if __name__=='__main__':main()
