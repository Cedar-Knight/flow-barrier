"""Game junction tests with fixed phases, two peak directions and two static baselines."""
import argparse
import csv
from pathlib import Path
import random
import shutil

import game_audit as game
import merge
import scores

ROOT = game.ROOT
ARCHIVE = ROOT/'study/data/lights'
BATCHES = tuple(f'lights{j}' for j in range(1,6))
LOADS = tuple(f'load{j}' for j in range(1,6))
POLICIES = ('fixed','fixed3','clock','aware')
SCENES = ('on_time','late','balanced')
END = 11264
require = game.require


def cases(name):
    if name in LOADS:
        yield from loads(name)
        return
    seeds = [781] if name=='lamp' else range(801+4*(int(name[-1])-1),805+4*(int(name[-1])-1))
    for seed in seeds:
        for index,scene in enumerate(SCENES):
            rng = random.Random(seed)
            trips = []
            for t in range(0,END,256):
                for d in range(3):
                    trips.append((len(trips),d,t+rng.randrange(256)))
            for peak,t in enumerate((1280,5888)):
                for i in range(96):
                    d = i%2 if scene=='balanced' else peak
                    trips.append((len(trips),d,t+(1024 if scene=='late' else 0)+rng.randrange(3072)))
            require(len(trips)==324,'Signal schedule length')
            for j in range(4):
                yield (seed,scene,POLICIES[(j+seed+index)%4]),trips


def loads(name):
    """Preserve the entire background and the same first 60 or 96 requests in each peak."""
    for (seed,scene,p),original in cases('lights'+name[-1]):
        if p!='fixed' or scene=='balanced':
            continue
        for level,n in enumerate((72,144)):
            trips=original[:132]
            rng=random.Random(270000+seed)
            for d,start in enumerate((1280,5888)):
                base=132+96*d
                frames=[r[2] for r in original[base:base+min(96,n-12)]]
                if n==144:
                    frames.extend(start+(1024 if scene=='late' else 0)+rng.randrange(3072)
                                  for j in range(36))
                for t in frames:
                    trips.append((len(trips),d,t))
            require(len(trips)==132+2*(n-12),'Nested signal demand')
            for j in range(3):
                rule=merge.POLICIES[(j+seed+level+(scene=='late'))%3]
                yield (seed,f'{scene}_{n}',rule),trips


def generate(folder, names=('lamp',*BATCHES)):
    folder.mkdir(exist_ok=True,parents=True)
    for name in names:
        items=list(cases(name))
        with (folder/(name+'.csv')).open('x',encoding='ascii',newline='') as f:
            writer=csv.writer(f,lineterminator='\n')
            writer.writerow(('seed','scene','rule','trip','direction','request'))
            for key,trips in items:
                writer.writerows(key+tr for tr in trips)
        print(name,len(items),sum(len(x) for _,x in items))


def phase_frames(n,side):
    cycles,remainder=divmod(n,256)
    if side:
        return 96*cycles+max(0,min(96,remainder-152))
    return 144*cycles+min(144,remainder)


def check_light(key,cars,events,record,end):
    tag=f'{key[0]} {key[1]} {key[2]}'
    links={record[name] for name in ('link0','link1','link2','linkC')}
    nodes={record['junction1'],record['junction2']}
    require(len(links)==4 and len(nodes)==2 and min(nodes|links)>0, 'Signal endpoints '+tag)
    require(all(ev['feeder']==record['link2'] for ev in events), 'Signal connector changed '+tag)
    require(not links.intersection({r[k] for r in cars for k in ('arm','exit')}),'Duplicate signal link '+tag)
    require(record['main_green']==phase_frames(end+1,False) and
            record['side_green']==phase_frames(end+1,True) and
            record['readbacks']==8*(end+1),'Signal timing '+tag)
    require(record['lost_flag']==0 and 0<=record['prior_changed']<=4*(1+end//256),
            'Signal control lost '+tag)
    for tr in cars:
        x,h,z,u,v=[tr[name] for name in ('crossing','held','held_red','first_hold','last_hold')]
        if tr['direction']==1:
            require((x,h,z,u,v)==(-1,0,0,-1,-1),'Outbound signal record '+tag)
            continue
        require(tr['approach']<x<tr['shared'] and 0<=z<=h<=tr['slow'], 'Crossing order '+tag)
        if not h:
            require(u==v==-1,'Phantom stop '+tag)
        else:
            require(tr['spawn']<u<=v<x and h<=v-u+1,'Stopped frames '+tag)
            side=tr['direction']==2
            green=phase_frames(v,side)-phase_frames(u-1,side)
            require(h-z<=green and z<=v-u+1-green,'Stop color '+tag)
    # Only the engineering probe needs an observed stop to demonstrate actuation.
    # A valid evaluation may have no stationary vehicles on a lightly used approach.
    if key[0]==781:
        require(all(sum(r['held_red'] for r in cars if r['direction']==d)>0 for d in (0,2)),
                'No observed wait at red '+tag)
    return nodes,links


def audit(folder,name):
    import re
    log=(folder/'run.txt').read_text(encoding='utf-8-sig')
    require('Fixed signals cycle 256 main 144 side 96 all-red 8+8' in log, 'Wrong timing plan')
    batch=300 if name=='lamp' else (400 if name in LOADS else 300)+int(name[-1])
    require(f'Driver ready trial seed {batch}\n' in log, 'Unexpected signal launch')
    trips,events,spacing=merge.audit(folder,name,cases,END)
    sig=game.groups(folder/'signals.csv')
    require(set(sig)==set(trips) and all(len(v)==1 for v in sig.values()),'Missing signal records')
    end=int(re.search(r'COMPLETE merge frame (\d+)',log).group(1))
    nodes,links=set(),set()
    for key,values in sig.items():
        n,l=check_light(key,trips[key],events[key],values[0],end)
        require(n.isdisjoint(nodes) and l.isdisjoint(links),'Reused intersection')
        nodes.update(n)
        links.update(l)
    return trips,events,spacing,sig


def freeze(name):
    import engine_checks
    folder=ROOT/'build/study'/name
    engine_checks.record(name)
    trips,events,spacing,sig=audit(folder,name)
    dest=ARCHIVE/name
    dest.mkdir(exist_ok=False,parents=True)
    for item in ('trips.csv','decisions.csv','switches.csv','spacing.csv','signals.csv','run.txt'):
        shutil.copyfile(folder/item,dest/item)
    print('Frozen',name,len(trips),'runs',sum(map(len,trips.values())),'trips',
          min(v[0]['min_cm'] for v in spacing.values()),'minimum cm')


def strip_counts(cars,swaps):
    """Count completed trips on the same physical approach before, during and after lending it."""
    inbound=[r for r in cars if r['channel']==2]
    outbound=[r for r in cars if r['channel']==4]
    before=after=0
    if swaps:
        arm=swaps[0]['segment2']
        require(all(e['segment2']==arm for e in swaps) and
                all(r['arm']==arm for r in inbound+outbound),'Different reversible approach')
        before=sum(r['admit']<swaps[0]['closed'] for r in outbound)
        after=sum(r['admit']>=swaps[-1]['opened'] for r in outbound)
    return dict(use=len(inbound),out_before=before,out_after=after,
                reused=int(bool(before and inbound and after)),
                drain_needed=sum(e['empty']>e['closed'] for e in swaps))


def records(base,names):
    stats=[]
    for name in names:
        trips,events,spacing,sig=audit(base/name,name)
        for key,cars in sorted(trips.items()):
            seed,scene,p=key
            swaps=events[key]
            light=sig[key][0]
            gap=spacing[key][0]
            def time(tr):
                return tr['finish']-tr['request']
            row=dict(batch=name,seed=seed,scene=scene,policy=p,n=len(cars),
                     total=sum(map(time,cars)),wait=sum(r['spawn']-r['request'] for r in cars),
                     road=sum(r['finish']-r['spawn'] for r in cars),slow=sum(r['held'] for r in cars),
                     red=sum(r['held_red'] for r in cars),stopped=sum(r['held']>0 for r in cars),
                     changes=len(swaps),**strip_counts(cars,swaps),
                     shared=sum(r['direction']!=1 for r in cars),
                     other_lane=sum(r['exit_lane']!=r['destination_lane'] for r in cars),
                     min_cm=gap['min_cm'],pairs=gap['pair_frames'],readbacks=light['readbacks'],
                     prior_changed=light['prior_changed'],last_exit=max(r['retire'] for r in cars))
            require(row['wait']+row['road']==row['total'],'Lost delay')
            for d,label in enumerate('ARC'):
                selected=[r for r in cars if r['direction']==d]
                row[label+'_n']=len(selected)
                row[label+'_p95']=scores.p95([time(t) for t in selected])
                row[label+'_frames']=sum(map(time,selected))
                row[label+'_road']=sum(t['finish']-t['spawn'] for t in selected)
                if d!=1:
                    row[label+'_approach']=sum(t['crossing']-t['spawn'] for t in selected)
                    row[label+'_red']=sum(t['held_red'] for t in selected)
            stats.append(row)
    return stats


def by_launch(data,names):
    """Use launches as blocks, with absolute denominators for an independent hand calculation."""
    rows=[]
    for batch in names:
        tests=[r for r in data if r['batch']==batch]
        strata=('72','144') if batch in LOADS else ('108','balanced')
        for level in strata:
            paired=[r for r in tests if (r['scene']=='balanced' if level=='balanced'
                    else r['scene'] in ('on_time','late') if level=='108' else
                    r['scene'].endswith('_'+level))]
            outcome=dict(batch=batch,peak=level)
            expected=None
            for rule in merge.POLICIES:
                cases=[r for r in paired if r['policy']==rule]
                ids=[(r['seed'],r['scene'],r['n']) for r in cases]
                require(len(ids)==(4 if level=='balanced' else 8) and
                        (expected is None or ids==expected),'Incomplete launch pairs')
                expected=ids
                outcome['trips_per_rule']=sum(r['n'] for r in cases)
                for field in ('total','wait','road','changes'):
                    outcome[rule+'_'+field]=sum(r[field] for r in cases)
            rows.append(outcome)
    return rows


def summarize(base=ARCHIVE,names=BATCHES,export=False,check_table=False):
    stats=records(base,names)
    load=all(n in LOADS for n in names)
    name='load-summary.csv' if load else 'lights-summary.csv'
    if export or check_table:
        require(tuple(names) in (BATCHES,LOADS),'Partial data cannot replace the evidence tables')
        writer=scores.write_rows if export else scores.verify_rows
        writer(scores.OUT/name,stats)
        writer(scores.OUT/name.replace('summary','launches'),by_launch(stats,names))
    totals=dict(cases=len(stats),trips=sum(r['n'] for r in stats),
                min_gap=min(r['min_cm'] for r in stats)/100,
                through=sum(r['shared'] for r in stats),last_exit=max(r['last_exit'] for r in stats))
    for k in ('pairs','changes','other_lane','readbacks','prior_changed'):
        totals[k]=sum(r[k] for r in stats)
    result={'counts':totals}
    if load:
        for level in ('72','144'):
            sub=[dict(r,scene=r['scene'].rsplit('_',1)[0]) for r in stats if r['scene'].endswith('_'+level)]
            result[level]=effects(sub,SCENES[:2],merge.POLICIES)
    else:
        result.update(effects(stats,SCENES,POLICIES))
    return result


def effects(stats,scenes,policies):
    import statistics as st
    result={}
    for scene in ('peaks',*scenes):
        result[scene]={}
        def select(p):
            return [r for r in stats if r['policy']==p and
                    (r['scene']!='balanced' if scene=='peaks' else r['scene']==scene)]
        fixed=select('fixed')
        for p in policies:
            data=select(p)
            n=sum(r['n'] for r in data)
            out=dict(n=n,mean=sum(r['total'] for r in data)/n)
            for k in ('wait','road','slow','red'):
                out[k]=sum(r[k] for r in data)/n
            for k in ('use','out_before','out_after','reused','drain_needed','changes','stopped'):
                out[k]=sum(r[k] for r in data)
            for d in 'ARC':
                count=sum(r[d+'_n'] for r in data)
                out[d+'_p95']=st.mean(r[d+'_p95'] for r in data)
                for k in ('frames','road','approach','red'):
                    field=d+'_'+k
                    if field in data[0]:
                        out[field]=sum(r[field] for r in data)/count
            blocks=[r['batch'] for r in data]
            alternatives=[x for x in policies if x!='aware'] if p=='aware' else ['fixed']
            for other in alternatives:
                paired=select(other)
                require(all(a['seed']==b['seed'] and a['scene']==b['scene'] and a['n']==b['n']
                            for a,b in zip(data,paired)), 'Bad matched pair')
                for key,field in [('total','vs_'),('road','road_vs_')]:
                    out[field+other]=scores.pair([r[key] for r in paired],[r[key] for r in data],blocks)
            excess=[max(a[d+'_p95']/b[d+'_p95'] for d in 'RC') for a,b in zip(data,fixed)]
            out['tail_over']=sum(v>1.1+1e-10 for v in excess)
            out['worst_tail_pct']=100*(max(excess)-1)
            result[scene][p]=out
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--plans',type=Path)
    ap.add_argument('--load-plans',type=Path)
    ap.add_argument('--freeze',nargs='+',choices=('lamp',*BATCHES,*LOADS))
    ap.add_argument('--probe',type=Path)
    args=ap.parse_args()
    if args.plans:
        generate(args.plans)
    elif args.load_plans:
        generate(args.load_plans,LOADS)
    elif args.freeze:
        for name in args.freeze:
            freeze(name)
    elif args.probe:
        cars,events,spacing,sig=audit(args.probe,'lamp')
        print('Signal setup',len(cars),'cases',min(v[0]['min_cm'] for v in spacing.values()),'min cm',
              sum(r['held_red'] for data in cars.values() for r in data),'frames stopped during red')
    else:
        print(summarize(export=True)['counts'])
