"""Audit local gameplay runs. Keep path diagnostics, censored cars and shutdown warnings visible."""
import argparse
import hashlib
from collections import Counter
from datetime import datetime
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
RUNS=HERE.parents[1]/'build/regional/city/runs'
EVID=HERE/'evidence'
sys.path.insert(0,str(HERE.parent/'graph'))
from records import check,rows,read_vehicles,validate,write_csv,to_json,digest
from diagnostics import inspect_log
from roadnet import Graph

def quant(x,q):
    return round(float(np.percentile(x,q)),4)

def isolation(folder):
    iso=list(rows(folder/'isolation.csv'))
    check(len(iso)>0 and len({row['pid'] for row in iso})==1,'Monitor coverage')
    check(all(row['interactive_windows']==row['foreground']=='0' for row in iso),'Observed on interactive desktop')
    check((folder/'save-check.txt').read_text().strip()=='unchanged','Save metadata')
    d=np.fromiter((int(row['ms']) for row in iso),np.int64)
    check(d[0]<5000 and np.all(np.diff(d)>=0) and d[-1]>d[0],'Invalid desktop clock')
    return dict(checks=len(iso),elapsed_s=d[-1].item()/1000,first_ms=int(d[0]),max_gap_ms=int(max(np.diff(d))),
                foreground_samples=0,interactive_window_samples=0,lab_visible_max=max(int(row['lab_visible']) for row in iso),
                cpu_seconds=round(float(iso[-1]['cpu_ms'])/1000,3),working_set_peak_mb=max(float(row['working_mb']) for row in iso))

def session_history(folder):
    pid=next(rows(folder/'isolation.csv'))['pid']
    audio=list(rows(folder/'sound.csv'))
    check(audio and audio[-1]['action']=='end' and all(x['pid']==pid for x in audio),'Audio monitor identity')
    owned=[r for r in audio if r['action'] in ('attach','sample','reapply')]
    active={x['session']:x for x in owned if x['action']=='attach'}
    end={x['session']:x for x in audio if x['action']=='restore'}
    check(len(active)==sum(r['action']=='attach' for r in owned) and
          len(end)==sum(r['action']=='restore' for r in audio),'Duplicate audio event')
    check(active and len(owned)>1,'No verified game audio lease')
    check(all(x['session'] in active for x in owned),'Unknown audio session')
    check(len(active)==sum(x['action']=='attach' for x in owned) and
          len(end)==sum(x['action']=='restore' for x in audio),'Repeated audio lease')
    check(all(r['muted']=='1' for r in owned) and not any('error' in r['action'] for r in audio),'Game session not muted')
    check(active.keys()==end.keys() and len(active)==int(audio[-1]['session']),'Open mixer lease')
    exits=[i for i,r in enumerate(audio) if r['action']=='process_exit']
    if exits:
        check(len(exits)==1 and all(r['action'] in ('restore','end') for r in audio[exits[0]+1:]) and
              not any(r['action']=='restore' for r in audio[:exits[0]]),'Restore before process exit')
        check(all(int(r['ms'])>=int(audio[exits[0]]['ms']) for r in end.values()),'Restore time')
    for k,v in active.items():
        check(end[k]['muted']==v['original_muted'] and v['session_level']==end[k]['session_level'],'Session restore')
    gaps=[int(w['ms'])-int(v['ms']) for v,w in zip(owned,owned[1:])]
    check(min(gaps)>=0 and max(gaps)<4000,'Audio confirmation gap')
    listener={}
    if (folder/'notices.csv').is_file():
        notices,=rows(folder/'notices.csv')
        listener={k:int(notices[k]) for k in ('listeners','wakeups')}
        check(listener['listeners']>0 and listener['wakeups']>=0,'Missing notification monitor')
    return dict(checks=len(owned),sessions=len(active),restored=len(end),longest_check_gap_ms=max(gaps),
                notification_monitor=listener,process_exit_confirmed_before_restore=bool(exits),
                reapplications=sum(r['action']=='reapply' for r in owned),
                initial_mutes=[v['original_muted'] for v in active.values()],
                first_mute_ms=int(owned[0]['ms']) if owned else None,
                pre_mix_max=max((float(v['peak']) for v in owned),default=None),
                pre_mix_nonzero=sum(float(v['peak'])>0 for v in owned))

def sound(folder):
    data=session_history(folder)
    q,=rows(folder/'quiet-end.txt')
    check(q['paused']=='1' and q['volume']=='0' and q['failed']=='0' and int(q['checks'])>0,'In-player sound')
    if 'mixer_checks' in q:check(int(q['mixer_checks'])>0,'No mixer check')
    return dict(**data,unity=q)

def audit(folder,require_clean=True):
    info=folder/'survey.log'
    log=info.read_text(encoding='utf8')
    mode,pace,player=(folder/'lab.txt').read_text().splitlines()[:3]
    city,n=(folder/'survey.txt').read_text().splitlines()
    end=int(n)
    check(city=='Fix the Traffic' and f'COMPLETE tick={n} ' in log and 'Exit dedicated survey' in log
          and not any(x in log for x in ('ERROR ','INTERRUPTED','Optics fault')),'Unfinished game')
    engine=(folder/'player.log').read_text(encoding='utf8',errors='replace')
    diagnostics=dict(inspect_log(folder))
    active=diagnostics['before_shutdown']
    if require_clean:
        check(not any(active[k] for k in ('road_path_errors','simulation_errors','exceptions')),str(active))
    renderer=next((line.partition('Renderer:')[2].strip() for line in engine.splitlines() if 'Renderer:' in line),'unknown')
    check(('NullGfxDevice:' in engine)==(player=='Headless'),'Unexpected render backend')
    events=list(rows(folder/'cost.csv'))
    ticks=[int(x['tick']) for x in events]
    check(ticks==list(range(0,end,256))+[end],'Lost cost frame')
    check(all(int(b['prior_calls'])==v-u for a,b,u,v in zip(events,events[1:],ticks,ticks[1:])),'Lost profiler call')
    check(len({int(x['game_frame'])-int(x['tick']) for x in events})==1,'Clock drift')
    check(len({(int(x['day_frame'])-int(x['tick']))%65536 for x in events})==1,'Day clock drift')
    elapsed=float(events[-1]['wall_ms'])
    cost=sum(float(x['observer_ms']) for x in events)
    values=dict(run=folder.name,mode=mode,pace=int(pace),player=player,renderer=renderer,frames=end,
                sim_seconds=round(elapsed/1000,4),frames_per_second=round(end*1000/elapsed,4),
                observer_ms_per_tick=round(cost/end,5),observer_wall_pct=round(100*cost/elapsed,3),
                observer_max_ms=max(float(x['max_ms']) for x in events),
                first=events[0],last=events[-1],game_version=log.splitlines()[0].split()[-1],
                desktop=isolation(folder),diagnostics=diagnostics)
    if (folder/'sound.csv').exists():values['sound']=sound(folder)
    if mode!='Clock':
        cars=read_vehicles(folder)
        values.update(validate(folder,cars))
        c=list(rows(folder/'census.csv'))
        check(int(c[0]['game_frame'])==int(events[0]['game_frame']) and values['end']==end,'Misaligned telemetry')
        g=Graph(folder)
        values.update(segments=len(g.segs),lanes=len(g.lanes),nodes=len(g.nodes))
        values.update(stopped_pct=round(100*np.mean(cars['v100']<10),4).item(),
                      stopped_avg=round(sum(int(r['stationary']) for r in c)/len(c),4),
                      active_avg=round(len(cars)/len(c),4),mean_speed=round(float(np.mean(cars['v100']))/100,6))
        for k,fields in {'segments':'segment a b road invert','lanes':'id segment slot a b direction'}.items():
            def signature(suffix):
                items=['|'.join(r[f] for f in fields.split()) for r in rows(folder/(k+suffix+'.csv'))]
                return hashlib.sha256('\n'.join(sorted(items)).encode()).hexdigest()
            values[k+'_signature']=signature('')
            check(signature('-end')==values[k+'_signature'],'Road or lane mapping failed to return')
    values['files']={p.name:digest(p) for p in sorted(folder.iterdir()) if p.is_file() and p.suffix in ('.csv','.log','.txt','.bin')}
    return values

def compare(a,b,folder):
    check(a['mode']==b['mode']=='Base' and a['player']==b['player'] and a['pace']==b['pace'],'Non-comparable baseline pair')
    check(a['segments_signature']==b['segments_signature'] and a['lanes_signature']==b['lanes_signature'],'Road or lane IDs changed')
    va,vb=({r['name']:r['sha256'] for r in rows(RUNS/x['run']/'versions.csv')} for x in (a,b))
    for key in va:
        if not key.endswith('.exe') and key!='TidalCity.dll':check(va[key]==vb[key],'Source or scenario change: '+key)
    pa,pb=(RUNS/x['run'] for x in (a,b))
    ca,cb=(list(rows(x/'cost.csv')) for x in (pa,pb))
    check(len(ca)==len(cb),'Run duration')
    clocks=('tick','game_frame','day_frame','night')
    check(all(x[k]==y[k] for x,y in zip(ca,cb) for k in clocks),'Simulation clocks')
    weather={k:max(abs(float(x[k])-float(y[k])) for x,y in zip(ca,cb)) for k in ('rain','fog','cloud')}
    # Paired differences describe a single pair, never confidence intervals.
    aa,bb=(list(rows(d/'census.csv')) for d in (pa,pb))
    summary={}
    for k in ('stationary','vehicles','tracked','population'):
        x,y=(np.array([int(r[k]) for r in table]) for table in (aa,bb))
        delta=y-x
        summary[k]=dict(a=round(float(np.mean(x)),4),b=round(float(np.mean(y)),4),
                        difference=round(float(np.mean(delta)),4),mae=round(float(np.mean(abs(delta))),4),
                        p95_abs=quant(abs(delta),95),max_abs=int(max(abs(delta))))
    paired=[]
    for x,y in zip(aa,bb,strict=True):
        check(x['game_frame']==y['game_frame'],'Time pairing')
        paired.append([x['tick'],x['game_frame']]+[r[k] for k in ('population','vehicles','stationary','tracked') for r in (x,y)])
    write_csv(folder/'paired.csv','tick frame pop_a pop_b cars_a cars_b stopped_a stopped_b tracked_a tracked_b',paired)
    absolute=[(datetime.fromisoformat(y['game_time'])-datetime.fromisoformat(x['game_time'])).total_seconds() for x,y in zip(ca,cb)]
    return dict(a=a['run'],b=b['run'],points=len(paired),weather_max_abs=weather,
                max_calendar_time_abs_seconds=max(map(abs,absolute)),summary=summary)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('runs',nargs='+')
    p.add_argument('--summary',type=Path)
    p.add_argument('--pair',action='store_true')
    p.add_argument('--pilot',action='store_true')
    args=p.parse_args()
    out={}
    for name in args.runs:
        s=audit(RUNS/name,not args.pilot)
        out[name]=s
        print(name,s['player'],s['frames'],'frames',s['frames_per_second'],'fps',
              s.get('observations',0),'rows',s.get('stopped_pct','-'),'% nearly stopped',
              s['observer_wall_pct'],'% simulation inside observer',s['desktop']['checks'],'desktop checks')
    if args.pair:
        check(args.summary and len(out)>=2,'Provide pair and summary destination')
        left,right=list(out.values())[:2]
        out['paired']=compare(left,right,args.summary.parent)
        print(out['paired'])
    if args.summary:to_json(args.summary,out)

if __name__=='__main__':main()
