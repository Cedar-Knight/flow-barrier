"""Weather and load checks for paired tests. No connection to control inputs."""
from collections import Counter
import math
from audit import rows,check,digest

def weather(folder):
    spec=folder/'weather.txt'
    if not spec.exists():
        check(not (folder/'weather.csv').exists() and not (folder/'initial.csv').exists(),'Undeclared weather')
        return None
    check(spec.read_text().strip()=='dry-v1','Unknown weather policy')
    end=int((folder/'survey.txt').read_text().splitlines()[1])
    active=('rain','fog','cloud','wet')
    target=('planned_rain','planned_fog','planned_cloud')
    maxima={k:0. for k in active}
    count=adjusted=exposed=forecast=0
    first=None
    for r in rows(folder/'weather.csv'):
        t=int(r['tick'])
        check(t==-1024+count and t<=end,'Weather sample gap')
        count+=1
        values={k:float(r[k]) for k in (*active,*target)}
        check(all(math.isfinite(v) for v in values.values()),'Invalid weather sample')
        check(all(float(r['after_'+k])==0 for k in active),'Nonzero dry observation')
        drift=any(values.values())
        check(int(r['corrected'])==int(drift),'Undeclared weather correction')
        adjusted+=int(drift)
        if any(values[k]!=0 for k in target):forecast+=1
        if any(values[k]!=0 for k in active):
            if first is None:first=t
            exposed+=1
            for k in active:maxima[k]=max(maxima[k],abs(values[k]))
    check(count==end+1025,'Incomplete weather history')
    cost=list(rows(folder/'cost.csv'))
    check([int(r['tick']) for r in cost]==list(range(0,end,256))+[end] and
          all(float(r[k])==0 for k in ('rain','fog','cloud') for r in cost),'Observer disagrees with weather')
    first_frame=int(cost[0]['game_frame'])-1024
    log=(folder/'survey.log').read_text(encoding='utf8')
    for phrase in ('Matched weather active',f'Matched weather restored corrections={adjusted}',
                   f'Initial fleet before warmup frame={first_frame}'):
        check(log.count(phrase+'\n')==1,'No weather or initial-state acknowledgement')
    vehicles=list(rows(folder/'initial.csv'))
    check(vehicles and len({r['id'] for r in vehicles})==len(vehicles) and all(
        int(r['frame'])==first_frame and int(r['id'])>0 and
        all(math.isfinite(float(r[k])) for k in ('x','y','z','vx','vy','vz')) for r in vehicles),'Initial vehicle audit')
    return dict(profile='dry-v1',samples=count,weather_corrections=adjusted,nonzero_targets=forecast,
        physical_nonzero_before_clamp=exposed,first_nonzero_before_clamp=first,max_before_clamp=maxima,
        initial_frame=first_frame,initial_vehicles=len(vehicles),initial_sha256=digest(folder/'initial.csv'),
        prewarm_ticks=1024,observed_nonzero_after_clamp=0)

def starts(folder):
    v=next(rows(folder/'census.csv'))
    check(int(v['tick'])==0,'Warmup endpoint')
    return {k:int(v[k]) for k in ('population','vehicles','tracked','stationary')}

def fleet(a,b):
    x,y=({int(r['id']):r for r in rows(f/'initial.csv')} for f in (a,b))
    together=x.keys()&y.keys()
    check(together,'No common fleet')
    def same(row1,row2,fields):return all(row1[k]==row2[k] for k in fields)
    model='model source target'.split()
    motion=model+'x y z vx vy vz'.split()
    return dict(slot_union=len(x.keys()|y.keys()),common_slots=len(together),
        same_model_and_od=sum(same(x[k],y[k],model) for k in together),
        same_model_od_position_and_velocity=sum(same(x[k],y[k],motion) for k in together),
        all_vehicle_fields_identical=x==y)

def pairing(action,control):
    a,b=weather(action),weather(control)
    check(bool(a)==bool(b),'One-sided weather control')
    x,y=starts(action),starts(control)
    out=dict(after_warmup=dict(trial=x,control=y,difference={k:x[k]-y[k] for k in x}))
    if a:
        check(a['initial_frame']==b['initial_frame'],'Different warmup clocks')
        out.update(weather_audit=dict(trial=a,control=b),loaded_fleet=fleet(action,control))
    return out
