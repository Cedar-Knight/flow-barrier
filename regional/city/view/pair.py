"""Prepare paired historical data on one joined road network. No per-frame UI work."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit import RUNS,EVID,rows,check,to_json,digest,write_csv,read_vehicles
from roadnet import Graph
from flows import decode

OBS=8
PERIOD=256
MIN_READINGS=8
GATE_M=4.
def projection(folder,cars):
    """Distance from reported car centre to its assigned lane curve, not a nearest-road reassignment."""
    graph=Graph(folder)
    lane,_=decode(graph,cars)
    control=np.zeros((max(graph.lanes)+1,4,2),np.float32)
    for r in rows(folder/'lanes.csv'):
        control[int(r['id'])]=[[float(r[p+c]) for c in 'xz'] for p in 'pqrs']
    u=np.linspace(0,1,17,dtype=np.float32)
    basis=np.array([(1-u)**3,3*u*(1-u)**2,3*(u**2)*(1-u),u**3],np.float32).T
    compact,index=np.unique(lane,return_inverse=True)
    pts=basis@control[compact]
    delta=pts[:,1:]-pts[:,:-1]
    scale=np.maximum(np.square(delta).sum(axis=2),1e-6)
    dist=np.empty(len(cars),np.float32)
    for start in range(0,len(cars),24576):
        sl=slice(start,start+24576)
        p=index[sl]
        dx=cars['x10'][sl,None].astype(np.float32)*.1-pts[p,:-1,0]
        dz=cars['z10'][sl,None].astype(np.float32)*.1-pts[p,:-1,1]
        ex,ez=delta[p,:,0],delta[p,:,1]
        t=np.clip((dx*ex+dz*ez)/scale[p],0,1)
        dist[sl]=np.sqrt(((dx-ex*t)**2+(dz-ez*t)**2).min(axis=1))
    valid=lane>0
    accepted=valid&(dist<=GATE_M)
    return accepted,dict(raw=len(lane),slot_matched=int(valid.sum()),within_4m=int(accepted.sum()),
        no_slot=int((~valid).sum()),outside_4m=int((valid&~accepted).sum()),
        residual_m_p50=round(float(np.median(dist[valid])),3),
        residual_m_p95=round(float(np.percentile(dist[valid],95)),3))

def prepare(folder,source,seg,step=128):
    cars=read_vehicles(folder)
    use,qa=projection(folder,cars)
    index=np.full(65536,-1,np.int32)
    index[seg]=np.arange(len(seg))
    census={int(r['tick']):r for r in rows(folder/'census.csv')}
    ticks=list(range(PERIOD,max(census)+1,step))
    # A strided field in a multi-million-row vehicle array must not be
    # copied on every window. Find every boundary in one search.
    bounds=np.searchsorted(np.ascontiguousarray(cars['t']),
                           np.column_stack((np.asarray(ticks)-PERIOD,ticks)),side='right')
    selected,meta=[],[]
    for t,(x,y) in zip(ticks,bounds,strict=True):
        batch=cars[x:y]
        matched=batch[use[x:y]]
        where=index[matched['segment']]
        check(np.all(where>=0) and y-x==sum(int(census[k]['vehicles']) for k in range(t-PERIOD+OBS,t+1,OBS)),'Missing census')
        total=np.bincount(where,minlength=len(seg))
        stopped=np.bincount(where[matched['v100']<10],minlength=len(seg))
        check(np.all(stopped<=total) and int(total.sum())==len(matched),'Map conservation')
        live=census[t]
        city_stopped=int(np.count_nonzero(batch['v100']<10))
        check(city_stopped==sum(int(census[k]['stationary']) for k in range(t-PERIOD+OBS,t+1,OBS)),'Stop census drift')
        colors=np.full(len(seg),-1,np.int16)
        enough=total>=MIN_READINGS
        colors[enough]=np.rint(stopped[enough]/total[enough]*1000).astype(np.int16)
        selected.append(colors)
        meta.append([source,t,int(live['game_frame']),int(live['population']),len(batch),city_stopped,int(total.sum()),int(stopped.sum()),
            int(enough.sum()),int((total==0).sum()),int(((total>0)&~enough).sum())])
    return np.stack(selected),meta,qa

def compare_street(a,b):
    """Admit a paired native experiment only after the independent street checks."""
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'road'))
    from windows import match
    from prove import mapping,safety
    for name in (a,b):check(name.isalnum(),'Run label')
    source=EVID/'street'
    trial,control=RUNS/b,RUNS/a
    link=source/(b+'-'+a)
    conditions=json.loads((link/'conditions.json').read_text())
    check(conditions['action']==b and conditions['control']==a and conditions['scope']=='descriptive','Wrong study')
    observed=match(trial,control)
    check(all(conditions[k]==v for k,v in observed.items()),'Paired clocks or setup changed')
    proof=json.loads((source/b/'verification.json').read_text())
    check(proof['mechanism_verified'] and proof['schedule']=='scripted','Unverified mechanism')
    verified={}
    for name in (a,b):
        item=json.loads((source/name/'audit.json').read_text())
        check(item['mode']=='Street' and item['run']==name,'Wrong audit')
        for k in ('versions.csv','actions.csv','street.txt','survey.txt','strip.csv','routes.csv','checks.csv'):
            check(digest(RUNS/name/k)==item['files'][k],'Historical trial changed '+k)
        verified[name]=item
    config=safety(trial)
    check(config==proof['guard'] or json.loads(json.dumps(config))==proof['guard'],'Guard ledger changed')
    maps,links=mapping(trial,config)
    check(maps==proof['network'],'Road proof changed')
    # The centreline of each borrowed lane reverses. Validate the same physical
    # footprint before projecting both arms onto the original control points.
    borrowed={r['lane_id'] for r in links}
    original={r['id']:r for r in rows(trial/'lanes.csv')}
    for suffix,inverted in (('-borrowed',True),('-end',False)):
        for lane in rows(trial/('lanes'+suffix+'.csv')):
            initial=original[lane['id']]
            order='srqp' if inverted and lane['id'] in borrowed else 'pqrs'
            check(all(abs(float(lane[x+c])-float(initial[y+c]))<.05
                      for x,y in zip('pqrs',order) for c in 'xyz'),'Spatial reassignment')
    stages=[config['request'],config['opened'],config['opened']+config['hold'],config['restored']]
    middle=(stages[1]+stages[2])//256*128
    check(middle-5*128-256>=stages[1] and middle<stages[2],'Insufficient continuous loan window')
    schedule=dict(middle=middle,stages=stages,segments=[int(r['segment']) for r in links],
                  control=a,trial=b,scope='One scripted street comparison')
    return verified,schedule

def make(folder,a='quietB',b='quietC',audit=None,street=False):
    folder.mkdir(parents=True,exist_ok=True)
    if street:
        check(folder==EVID/'view'/(b+'-'+a),'Keep the untreated pair separate')
        verified,schedule=compare_street(a,b)
    else:
        db=json.loads((audit or (EVID/'aa'/'summary.json')).read_text())
        verified={k:v for k,v in db.items() if 'run' in v}
        check((db['paired']['a'],db['paired']['b'])==(a,b),'Select an audited pair')
    data=[]
    qa={}
    for name in (a,b):
        root=RUNS/name
        info=verified[name]
        check(info['mode']==('Street' if street else 'Base'),'Unexpected experiment')
        for k in ('nodes.csv','segments.csv','lanes.csv','cars.bin','census.csv','cost.csv'):
            check(digest(root/k)==info['files'][k],'Baseline changed: '+k)
        data.append(root)
    check(a!=b and all(verified[a][k]==verified[b][k] for k in ('lanes_signature','segments_signature')),'Pair')
    nodes={int(n['node']):n for n in rows(data[0]/'nodes.csv')}
    network=sorted(rows(data[0]/'segments.csv'),key=lambda v:int(v['segment']))
    seg=[int(s['segment']) for s in network]
    xy=lambda n:[nodes[int(n)][c] for c in 'xyz']
    write_csv(folder/'roads.csv','segment a b ax ay az bx by bz length invert',
        ([s['segment'],s['a'],s['b'],*xy(s['a']),*xy(s['b']),s['length'],s['invert']] for s in network))
    maps=[];intervals=[]
    for idx,d in enumerate(data):
        pixels,meta,qa[d.name]=prepare(d,idx,seg)
        maps.append(pixels);intervals.append(meta)
    check(all(r[1:3]==s[1:3] for r,s in zip(*intervals)) and maps[0].shape==maps[1].shape,'Time mismatch')
    write_csv(folder/'timeline.csv','run t frame population car_samples stopped mapped mapped_stopped colored empty sparse',
              intervals[0]+intervals[1])
    pixels=np.stack(maps)
    check(pixels.min()>=-1 and pixels.max()<=1000,'Map value')
    pixels.astype('<i2').tofile(folder/'overlay.bin')
    qa.update(shape=list(pixels.shape),names=[a,b],window=PERIOD,cadence=OBS,min_points=MIN_READINGS,gate_m=GATE_M,
        files={file:digest(folder/file) for file in ('roads.csv','timeline.csv','overlay.bin')})
    if street:
        qa['comparison']=schedule
        span=' '.join(map(str,[schedule['middle'],*schedule['stages']]))
        text=' '.join(map(str,schedule['segments']))+'\n'+span+'\n'
        (folder/'trial.txt').write_bytes(text.encode('ascii'))
        qa['files']['trial.txt']=digest(folder/'trial.txt')
    to_json(folder/'maps.json',qa)
    return qa

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--out',type=Path,default=EVID/'view')
    cli.add_argument('--pair',nargs=2,default=['quietB','quietC'])
    opts=cli.parse_args()
    different=list(opts.pair)!=['quietB','quietC']
    if different:
        check(all(n.isalnum() for n in opts.pair),'Run labels')
        opts.out=opts.out/(opts.pair[1]+'-'+opts.pair[0])
    print(make(opts.out,*opts.pair,street=different))
