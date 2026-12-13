"""Adjacent-sample path movements at an unmodified game junction. No control or new demand."""
from collections import Counter
import argparse
from pathlib import Path
import shutil

import city
from game_audit import require

HOME=city.ROOT/'study/data/watch'
TIMES=tuple(range(4096,20481,8))
ARMS=city.ARMS
PHASES=('Red','Green','GreenToRed','RedToGreen','none')


def lane_map(folder):
    rows=[r for r in city.read(folder/'lanes.csv') if int(r['segment']) in ARMS]
    require(rows==list(city.read(city.DATA/'lanes.csv')), 'Junction lane map changed')
    return {(int(r['segment']),int(r['lane'])):int(r['to_node'])==city.NODE for r in rows}


def snapshots(folder):
    direction=lane_map(folder)
    log=(folder/'run.txt').read_text(encoding='utf-8-sig')
    require(all(tag in log for tag in ('1.21.2-f5-steam-win','Driver ready watch','Junction 12489',
                                        'NewGameFromScenario','COMPLETE watch 20480','Exit after 2561 observations'))
            and 'FAILED' not in log and 'Stopped before' not in log,'Incomplete watch')
    rows=list(city.read(folder/'phases.csv'))
    require([(int(r['frame']),int(r['segment'])) for r in rows]==[(t,s) for t in TIMES for s in ARMS],
            'Signal sampling gap')
    totals={}
    state={}
    for r in rows:
        t,s=int(r['frame']),int(r['segment'])
        v=r['state']
        numbers=tuple(int(r[k]) for k in ('active_cars','tracked_cars','selected','light_flag'))
        a,b,c,f=numbers
        require(0<=c<=b<=a and f==int(v!='none') and v in PHASES and
                totals.setdefault(t,numbers)==numbers,'Invalid signal sample')
        state[t,s]=v
    seen={t:{} for t in TIMES}
    for r in city.read(folder/'cars.csv'):
        t,i,s,l,spd,origin,dest,path=(int(r[k]) for k in
            ('frame','id','segment','lane','speed100','origin','destination','path'))
        require(t in seen and i>0 and i not in seen[t] and spd>=0 and (s,l) in direction and path>0
                and min(origin,dest)>=0,'Invalid vehicle sample')
        seen[t][i]=(s,l,direction[s,l],spd<10,origin,dest,path)
    require(all(len(seen[t])==totals[t][2] for t in TIMES),'Watch vehicle count')
    return seen,state,totals


def transitions(seen):
    rows=[]
    for t in TIMES[1:]:
        for i,y in seen[t].items():
            x=seen[t-8].get(i)
            if x is None or not x[2] or y[2]:
                continue
            if x[4:6]!=y[4:6]:
                continue
            rows.append(dict(frame=t,vehicle=i,source=x[0],from_lane=x[1],receiving=y[0],to_lane=y[1],
                             same_path=int(x[6]==y[6]),both_endpoints=int(x[4]>0 and x[5]>0)))
    return rows


def summarize(folder=HOME,export=False,check_table=False):
    import scores
    seen,states,totals=snapshots(folder)
    events=transitions(seen)
    if export or check_table:
        writer=scores.write_rows if export else scores.verify_rows
        writer(scores.OUT/'watch-transitions.csv',events)
    stop=Counter()
    occupancy=Counter()
    for t in TIMES[1:]:
        for s,l,d,stationary,*_ in seen[t].values():
            k=(t,s,d)
            occupancy[k]+=1
            if stationary:
                stop[k]+=1
                stop[t,s,d,l]+=1
    def tabulate(frames):
        visits=[ev for ev in events if frames[0]<=ev['frame']<=frames[-1]]
        movements=Counter((e['source'],e['receiving']) for e in visits)
        arms={}
        for s in ARMS:
            acts=[t for t in frames if stop[t,s,True]]
            counts=Counter(states[t,s] for t in frames)
            with_halt=Counter(states[t,s] for t in acts)
            arms[str(s)]=dict(mean_in=sum(occupancy[t,s,True] for t in frames)/len(frames),
                mean_in_stop=sum(stop[t,s,True] for t in frames)/len(frames),
                mean_out_stop=sum(stop[t,s,False] for t in frames)/len(frames),
                halted_in=len(acts),halted_out=sum(bool(stop[t,s,False]) for t in frames),
                signals={v:counts[v] for v in PHASES},
                signals_at_stop={v:with_halt[v] for v in PHASES},
                turns={str(y):movements[s,y] for y in ARMS},
                same_path=sum(e['same_path'] for e in visits if e['source']==s),
                both_endpoints=sum(e['both_endpoints'] for e in visits if e['source']==s),
                same_15853=sum(e['same_path'] for e in visits if e['source']==s and e['receiving']==15853),
                movements=sum(movements[s,y] for y in ARMS))
        return dict(start=frames[0],last=frames[-1],samples=len(frames),arms=arms,
                 linked=len(visits),path_same=sum(r['same_path'] for r in visits),
                 source_both=sum(bool(stop[t,103,True,4] and stop[t,103,True,6]) for t in frames),
                 source_exit_together=sum(bool(stop[t,103,True] and stop[t,15853,False]) for t in frames),
                 three_or_more=sum(sum(int(stop[t,s,True]>0) for s in ARMS)>=3 for t in frames))
    result=tabulate(TIMES[1:])
    result['blocks']=[tabulate(TIMES[j:j+512]) for j in range(1,len(TIMES),512)]
    result['tracked_pct']=100*sum(totals[t][1] for t in TIMES[1:])/sum(totals[t][0] for t in TIMES[1:])
    result['observations']=sum(totals[t][2] for t in TIMES[1:])
    require(len(result['blocks'])==4 and sum(r['linked'] for r in result['blocks'])==result['linked'],
            'Watch block totals')
    return result


def archive(folder):
    import engine_checks
    engine_checks.record(folder.name)
    a=summarize(folder)
    HOME.mkdir(parents=True,exist_ok=False)
    for name in ('cars.csv','phases.csv','run.txt'):
        shutil.copyfile(folder/name,HOME/name)
    shutil.copyfile(city.DATA/'lanes.csv',HOME/'lanes.csv')
    require(summarize()==a,'Frozen observation changed')
    return a


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--freeze',action='store_true')
    args=cli.parse_args()
    study=archive(city.ROOT/'build/study/watch') if args.freeze else summarize()
    print(study['samples'],'snapshots',study['observations'],'observations',study['linked'],'linked movements')
    print(study['arms']['103'])
