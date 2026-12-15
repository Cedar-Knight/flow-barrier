"""Whole-run layer built directly from samples, independent of moving windows."""
from pair import RUNS,EVID,rows,projection,read_vehicles,digest,check,write_csv,to_json
import json
import numpy as np

def counts(ix,tag,n):
    # Observed disjoint time blocks or unique lifetimes per link.
    unique=np.unique(np.asarray(tag,dtype=np.int64)*n+ix)
    return np.bincount(unique%n,minlength=n)

def make(name,meta,links,study,end,expected):
    folder=RUNS/name
    verify=json.loads((EVID/'street'/name/'audit.json').read_text())
    for file in ('cars.bin','lanes.csv','census.csv'):
        check(digest(folder/file)==verify['files'][file],'Changed whole-run source '+file)
    cars=read_vehicles(folder)
    use,quality=projection(folder,cars)
    check(quality==meta[name] and int(cars['t'].max())==end,'Projection drift')
    use&=cars['t']>0
    n=len(links)
    lookup=np.full(65536,-1,dtype=np.int32)
    lookup[links]=np.arange(n)
    where=lookup[cars['segment'][use]]
    check(np.all(where>=0),'Unknown segment')
    total=np.bincount(where,minlength=n)
    stop=np.bincount(where[cars['v100'][use]<10],minlength=n)
    people=counts(where,cars['identity'][use],n)
    blocks=counts(where,(cars['t'][use]-1)//256,n)
    eligible=(total>=128)&(people>=4)&(blocks>=4)
    color=np.full(n,-1,dtype=np.int16)
    color[eligible]=np.rint(stop[eligible]*1000./total[eligible]).astype(np.int16)
    raw=cars['t']>0; assigned=raw&np.isin(cars['segment'],study)
    still=cars['v100']<10
    values=(int(raw.sum()),int((raw&still).sum()),int(assigned.sum()),int((assigned&still).sum()))
    check(values==tuple(int(expected[k]) for k in ('city_samples','city_stopped','corridor_samples','corridor_stopped')),
        'Study totals differ')
    census=list(rows(folder/'census.csv'))
    check([int(z['tick']) for z in census]==list(range(0,end+1,8)),'Clock')
    check(values[0]==sum(int(z['vehicles']) for z in census[1:]) and
          values[1]==sum(int(z['stationary']) for z in census[1:]),'Population totals')
    return [end,int(census[-1]['game_frame']),*values,int(total.sum()),int(stop.sum()),int(eligible.sum())],\
        list(zip(links,total,stop,people,blocks,color,strict=True))

def build():
    source=EVID/'street'
    choice=json.loads((source/'selection.json').read_text())
    path=EVID/'view'/(choice['trial']+'-'+choice['control'])
    meta=json.loads((path/'maps.json').read_text())
    names=[choice['control'],choice['trial']]
    check(meta['names']==names,'Wrong whole-city sources')
    for n,h in meta['files'].items():check(digest(path/n)==h,'Changed trend map')
    links=[int(r['segment']) for r in rows(path/'roads.csv')]
    study=meta['comparison']['segments']
    data={r['run']:r for r in rows(source/'study_counts.csv')}
    summaries=[];links_rows=[];measurements=[]
    for i,name in enumerate(names):
        summary,locations=make(name,meta,links,study,32768,data[name])
        summaries.append([i,*summary])
        links_rows.extend([i,*v] for v in locations)
        measurements.append(np.array(locations)[:,-1])
    check(summaries[0][1:3]==summaries[1][1:3],'Whole-run clocks')
    a,b=measurements
    valid=(a!=-1)&(b!=-1)
    change=b[valid]-a[valid]
    write_csv(path/'total.csv','arm ticks frame samples stopped road road_stopped located map_stopped eligible',summaries)
    write_csv(path/'link_counts.csv','arm segment samples stopped identities blocks color',links_rows)
    result=dict(names=names,range='0 < tick <= 32768',period=8,city='All reported car samples',
        study='Assigned segments',layer='Assigned segments within 4 m of surveyed lane',
        threshold=dict(samples=128,identities=4,blocks=4,block_ticks=256),
        valid=int(valid.sum()),fewer=int((change<0).sum()),same=int((change==0).sum()),more=int((change>0).sum()),
        files={n:digest(path/n) for n in ('total.csv','link_counts.csv','maps.json')})
    to_json(path/'overview.json',result)
    print(summaries,result)

if __name__=='__main__':build()
