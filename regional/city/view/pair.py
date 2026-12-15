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
    selected,meta=[],[]
    for t in ticks:
        x,y=np.searchsorted(cars['t'],(t-PERIOD,t),side='right')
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

def make(folder,a='quietB',b='quietC',audit=None):
    folder.mkdir(parents=True,exist_ok=True)
    db=json.loads((audit or (EVID/'aa'/'summary.json')).read_text())
    # The two source ledgers need to be exactly the ones in the recorded audit.
    verified={k:v for k,v in db.items() if 'run' in v}
    check((db['paired']['a'],db['paired']['b'])==(a,b),'Select an audited pair')
    data=[]
    qa={}
    for name in (a,b):
        root=RUNS/name
        info=verified[name]
        check(info['mode']=='Base','A/A only')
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
    to_json(folder/'maps.json',qa)
    return qa

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--out',type=Path,default=EVID/'view')
    cli.add_argument('--pair',nargs=2,default=['quietB','quietC'])
    opts=cli.parse_args()
    print(make(opts.out,*opts.pair))
