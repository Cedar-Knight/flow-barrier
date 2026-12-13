"""Connected test networks with native game traffic, shared exits and a common dispatch rule."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import random
import re
import shutil
import statistics as st

import game_audit as game
from plans import ROOT
import scores

ARCHIVE = ROOT/'study/data/merge'
BATCHES = tuple(f'merge{j}' for j in range(1,6))
POLICIES = ('fixed','clock','aware')
SCENES = ('peak','side','balanced','light')
END = 6400
COUNT = {'peak':207,'side':255,'balanced':207,'light':135}
require = game.require


def cases(name):
    seeds = [581] if name=='probe' else range(601+4*(int(name[-1])-1),605+4*(int(name[-1])-1))
    for seed in seeds:
        for index,scene in enumerate(SCENES):
            rng = random.Random(seed)
            trips = []
            for t in range(0,END,256):
                for d in range(3):
                    trips.append((len(trips),d,t+rng.randrange(256)))
            for n in range(60 if scene=='light' else 132):
                direction = n%2 if scene=='balanced' else 0
                trips.append((len(trips),direction,1280+rng.randrange(3072)))
            if scene=='side':
                for _ in range(48):
                    trips.append((len(trips),2,1280+rng.randrange(3072)))
            require(len(trips)==COUNT[scene], 'Merge schedule length')
            for j in range(3):
                rule = POLICIES[(j+seed+index)%3]
                yield (seed,scene,rule),trips


def generate(folder):
    folder.mkdir(exist_ok=True,parents=True)
    for name in ('probe',*BATCHES):
        items=list(cases(name))
        with (folder/(name+'.csv')).open('x',encoding='ascii',newline='') as f:
            writer=csv.writer(f,lineterminator='\n')
            writer.writerow(('seed','scene','rule','trip','direction','request'))
            for key,trips in items:
                writer.writerows(key+tr for tr in trips)
        print(name,len(items),sum(len(x) for _,x in items))


def check_case(key, expected, trips, events, decisions, distances, end, horizon=END):
    """Rebuild schedules, detector coverage, travel direction and dispatch timing from event logs."""
    rule = key[2]
    actual = sorted((tr['trip'],tr['direction'],tr['request']) for tr in trips)
    require(actual==expected, f'Mismatched merge schedule {key}')
    require(len(distances)==1 and distances[0]['length_cm']==435 and distances[0]['min_cm']>=435
            and distances[0]['overlap_frames']==0, f'Center separation {key}')
    tick=Counter()
    queues=[[],[],[]]
    arms={}
    exits={}
    assigned={}
    for tr in trips:
        i,d,t,ch = (tr[n] for n in ('trip','direction','request','channel'))
        a,s,p,b,f,r = (tr[n] for n in ('admit','spawn','approach','shared','finish','retire'))
        require(ch in ((0,1,2),(3,4),(5,))[d], f'Wrong direction {key}')
        require(t<=a<s<=p<f<r<=end and 0<=tr['slow']<=r-s+1, f'Detection order {key}')
        require(arms.setdefault(2 if ch==4 else ch,tr['arm'])==tr['arm'] and tr['arm']>0,
                f'Approach ID changed {key}')
        if d==1:
            require(tr['exit']==0 and b==-1 and 15000<=tr['end_cm']<=18800 and
                    tr['exit_lane']==tr['destination_lane']==-1, f'Reverse detector {key}')
        else:
            branch = 0 if ch in (0,5) else 1
            require(p<b<f and tr['exit']>0 and 40500<=tr['end_cm']<=43000, f'Exit detector {key}')
            require(exits.setdefault(branch,tr['exit'])==tr['exit'],f'Common exit missing {key}')
            lane=tr['destination_lane']
            require(0<=tr['exit_lane']<=2 and lane in (0,2) and assigned.setdefault(ch,lane)==lane,
                    f'Exit lane inconsistent {key}')
        queues[d].append((t,i,a))
        tick[s]+=1
        tick[r]-=1
    links=set(arms.values())|set(exits.values())
    require(set(arms)=={0,1,2,3,5} and len(exits)==2 and len(links)==7, f'Crossed lanes {key}')
    require(assigned[0]==0 and assigned[1]==assigned[5]==2 and
            assigned.get(2,0)==0,f'Incorrect receiving lane {key}')
    # Rebuild whether an earlier car was on the same approach at each admission.
    timeline=sorted(trips,key=lambda r:(r['admit'],r['direction'],r['trip']))
    active=[[] for _ in range(6)]
    for r in timeline:
        t,ch = r['admit'],r['channel']
        active[ch]=[e for e in active[ch] if e>t]
        ahead=r['ahead_cm']
        require(600<=ahead<=43000 if active[ch] else ahead==-1, f'Entry gap {key}')
        active[ch].append(r['retire'])
    for q in queues:
        a=[r[2] for r in sorted(q)]
        require(a==sorted(a), f'Queue order {key}')
    occupied,previous,pairs=0,0,0
    for t,delta in sorted(tick.items()):
        pairs+=(t-previous)*occupied*(occupied-1)//2
        occupied+=delta
        previous=t
    require(occupied==0 and pairs>0 and pairs==distances[0]['pair_frames'], f'Missing distance checks {key}')
    require([r['time'] for r in decisions]==list(range(0,end+1,256)), f'Decision gap {key}')
    actual_targets={}
    first=3 if rule=='fixed3' else 2
    target=first
    for r in decisions:
        t=r['time']
        recent=[sum(t-512<=time<t for time,_,_ in q) for q in queues[:2]]
        waiting=[sum(time<t<=a for time,_,a in q) for q in queues]
        proposal=game.proposed(rule,t,recent,waiting[:2],0,target,3,2)
        target=max(2,proposal) if t<horizon else first
        actual_targets[t]=target
        layout=next((e['new_in'] for e in events[::-1] if e['opened']<t),first)
        recorded=[r[k] for k in ('n_in','n_out','q_in','q_out','q_side','current','target')]
        require(recorded==recent+waiting+[layout,target], f'Merge decision mismatch {key} {t}')
    previous_close=-1
    layout=first
    strip=None
    required=[]
    indexed={r['closed']:r for r in events}
    times=set(actual_targets)|set(indexed)|{r['opened']+1 for r in events if r['opened']<end}
    for t in sorted(times):
        if t<=previous_close or layout==actual_targets[256*(t//256)]:
            continue
        require(t in indexed,f'Missing closure at {t}')
        required.append(t)
        e=indexed[t]
        old=4 if layout==2 else 2
        require(e['old_in']==layout and e['from_channel']==old and e['to_channel']==6-old,
                f'Wrong lane closed {key}')
        ids=tuple(e['segment'+str(j)] for j in range(1,4))+(e['feeder'],)
        require(min(ids)>0 and len(set(ids))==4 and ids[1]==arms[2] and strip in (None,ids)
                and set(ids).intersection(links)=={arms[2]},
                f'Reversible strip replaced {key}')
        strip=ids
        last=max([t]+[tr['retire'] for tr in trips if tr['channel']==old and tr['admit']<t])
        previous_close=e['opened']
        require(e['empty']==last and previous_close==last+64 and previous_close<=end, f'Bad clearance {key}')
        require(not any(t<=tr['admit']<previous_close and tr['channel'] in (2,4) for tr in trips),
                f'Entry on closed track {key}')
        layout=5-layout
        require(e['new_in']==layout,f'Bad reopening {key}')
    require(required==[r['closed'] for r in events] and layout==first,f'Switch order {key}')
    for tr in trips:
        if tr['channel'] in (2,4):
            l=next((e['new_in'] for e in events[::-1] if e['opened']<=tr['admit']),first)
            require((tr['channel']==2)==(l==3),f'Wrong-way entry {key}')
    return links.union(strip or ())


def audit(folder, name, schedules=cases, horizon=END):
    log=(folder/'run.txt').read_text(encoding='utf-8-sig')
    tag=re.findall(r'COMPLETE merge frame (\d+) checked trips (\d+)',log)
    expected=dict(schedules(name))
    count=sum(map(len,expected.values()))
    require('FAILED' not in log and len(tag)==1 and int(tag[0][1])==count and
            '1.21.2-f5-steam-win' in log and 'Sedan controller PassengerCarAI' in log and
            'Merge routes ready' in log and 'Output Highway car lanes 3' in log and
            f'Created {len(expected)} connected networks, entry gap 6, two wide exits, layout 585' in log and
            'NewGameFromScenario' in log, 'Incomplete merge run')
    end=int(tag[0][0])
    require(horizon<=end<=17344,'Invalid stop time')
    trips,events,decisions,spacing = [game.groups(folder/(s+'.csv')) for s in
                                      ['trips','switches','decisions','spacing']]
    require(set(expected)==set(trips)==set(decisions)==set(spacing) and set(events)<=set(expected),
            'Incomplete coverage')
    scope=set()
    for key,original in expected.items():
        links=check_case(key,original,trips[key],events[key],decisions[key],spacing[key],end,horizon)
        require(links.isdisjoint(scope),'Shared links between trials')
        scope.update(links)
    return trips,events,spacing


def freeze(name):
    folder=ROOT/'build/study'/name
    player=(folder/'player.log').read_text(errors='replace')
    require('Simulation terminated' in player and 'Path find error' not in
            player.split('Waiting for simulation to quit')[0],'Premature freeze or path error')
    audit(folder,name)
    dest=ARCHIVE/name
    dest.mkdir(exist_ok=False,parents=True)
    for item in ('trips.csv','decisions.csv','switches.csv','spacing.csv','run.txt'):
        shutil.copyfile(folder/item,dest/item)
    print('Frozen',name)


def summarize(names=BATCHES,base=ARCHIVE,export=False,check_table=False):
    stats=[]
    for name in names:
        trips,switches,spacing=audit(base/name,name)
        for (seed,scene,p),data in sorted(trips.items()):
            events=switches[seed,scene,p]
            distances=spacing[seed,scene,p][0]
            def time(tr):
                return tr['finish']-tr['request']
            row = dict(batch=name,seed=seed,scene=scene,policy=p,n=len(data),
                       total=sum(map(time,data)),wait=sum(t['spawn']-t['request'] for t in data),
                       moving=sum(t['finish']-t['spawn'] for t in data),
                       changes=len(events),use=sum(t['channel']==2 for t in data),
                       shared=sum(t['direction']!=1 for t in data),
                       other_lane=sum(t['exit_lane']!=t['destination_lane'] for t in data),
                       queued_switches=sum(e['empty']>e['closed'] for e in events),
                       min_cm=distances['min_cm'],pairs=distances['pair_frames'])
            for d,label in enumerate('ARC'):
                selected=[t for t in data if t['direction']==d]
                row[label+'_n']=len(selected)
                row[label+'_p95']=scores.p95([time(t) for t in selected])
                row[label+'_frames']=sum(map(time,selected))
            stats.append(row)
    if export:
        scores.write_rows(scores.OUT/'merge-summary.csv',stats)
    elif check_table:
        scores.verify_rows(scores.OUT/'merge-summary.csv',stats)
    result=dict(counts=dict(cases=len(stats),trips=sum(r['n'] for r in stats),
                    pairs=sum(r['pairs'] for r in stats),changes=sum(r['changes'] for r in stats),
                    min_gap=min(r['min_cm'] for r in stats)/100,
                    through=sum(r['shared'] for r in stats),
                    other_lane=sum(r['other_lane'] for r in stats)))
    for scene in SCENES:
        outcomes=result[scene]={}
        def by(policy):
            return [r for r in stats if r['policy']==policy and r['scene']==scene]
        def time_by(policy):
            return [r['total'] for r in by(policy)]
        for p in POLICIES:
            data=by(p)
            n=sum(r['n'] for r in data)
            blocks=[r['batch'] for r in data]
            outcome = dict(n=n,mean=sum(time_by(p))/n,
                wait=sum(r['wait'] for r in data)/n, after_spawn=sum(r['moving'] for r in data)/n,
                use=sum(r['use'] for r in data),changes=sum(r['changes'] for r in data),
                vs_fixed=scores.pair(time_by('fixed'),time_by(p),blocks),
                vs_clock=scores.pair(time_by('clock'),time_by(p),blocks))
            for d in 'ARC':
                outcome[d+'_p95']=st.mean(r[d+'_p95'] for r in data)
                outcome[d+'_mean']=sum(r[d+'_frames'] for r in data)/sum(r[d+'_n'] for r in data)
            paired=by('fixed')
            require(all(a['seed']==b['seed'] and a['n']==b['n'] for a,b in zip(data,paired)),
                    'Pair labels changed')
            changes=[max(a[d+'_p95']/b[d+'_p95'] for d in 'RC') for a,b in zip(data,paired)]
            outcome['tail_over']=sum(v>1.1+1e-10 for v in changes)
            outcome['worst_tail_pct']=100*(max(changes)-1)
            outcome['after_spawn_vs_fixed']=scores.pair([r['moving'] for r in paired],
                                                        [r['moving'] for r in data],blocks)
            outcomes[p]=outcome
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--plans',type=Path)
    ap.add_argument('--freeze',nargs='+',choices=BATCHES)
    ap.add_argument('--probe',type=Path)
    args=ap.parse_args()
    if args.plans:
        generate(args.plans)
    elif args.freeze:
        for name in args.freeze:
            freeze(name)
    elif args.probe:
        require(args.probe.name=='probe', 'Unexpected probe folder')
        # Keep development out of the efficacy comparisons.
        trips, events, spacing=audit(args.probe,'probe')
        print('Engineering check',len(trips),'cases',sum(map(len,trips.values())),'trips',
              sum(map(len,events.values())),'direction changes',
              min(v[0]['min_cm'] for v in spacing.values()),'minimum cm')
        require(any(t['channel']==2 for t in trips[581,'peak','aware']),'Reversed lane not used')
    else:
        print(summarize(export=True)['counts'])
