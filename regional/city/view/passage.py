"""Match the three measured passages in the independent street film. No interpolation."""
import csv
from hashlib import sha256
import json
from math import floor,dist,isfinite
import gzip
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3]
E=ROOT/'regional/city/evidence'


def read(path):return json.loads(path.read_bytes())
def sha(path):return sha256(path.read_bytes()).hexdigest()
def require(value,label):
    if not value:raise ValueError(label)
def table(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def source_hash(path):
    audit=read(path/'audit.json')['files']
    return audit['witness.csv']


def export():
    street=E/'street/railF2'
    raw=ROOT/'build/regional/city/runs/railF2/witness.csv'
    original=source_hash(street)
    require(sha(raw)==original,'Raw witness stream changed')
    cars={r['vehicle']:(int(r['first']),int(r['last'])) for r in table(street/'vehicles.csv')
          if r['phase']=='borrowed' and r['linked']=='1'}
    data=[r for r in table(raw) if r['vehicle'] in cars and int(r['tick'])%8==0
          and cars[r['vehicle']][0]<=int(r['tick'])<=cars[r['vehicle']][1]]
    dest=street/'linked_witness.csv'
    with dest.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(data[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(data)
    (street/'linked_witness.json').write_text(json.dumps(dict(samples=len(data),source=original,extract=sha(dest)),
                                             sort_keys=True,indent=2)+'\n',encoding='utf8',newline='\n')


def match(legs,witness,positions):
    data={}
    for r in witness:
        error=float(r['distance'])
        require(isfinite(error) and error>=0,'Invalid lateral distance')
        if r['intersect']!='1' or r['assigned']!='1' or error>1.35:continue
        ident=(r['vehicle'],int(r['tick']))
        sample=positions.get(ident)
        require(sample and sample['segment']==r['segment'] and sample['slot']==r['slot']
                and int(sample['path'])>0 and sample['path']==r['path'] and r['state']=='3','Path mismatch')
        require(r['segment'] in legs,'Outside surveyed road')
        offset,start,length,index,lane=legs[r['segment']]
        require(r['lane_id']==lane and r['slot']=='7' and float(r['along'])>=0,'Lane mismatch')
        x,z=[int(sample[k+'10'])/10 for k in ('x','z')]
        require(dist((x,z),(float(r['x']),float(r['z'])))<.08,'Observer mismatch')
        progress=x-start[0]
        if not 0<=progress<=length or abs(z-start[1])>1.5:continue
        require(ident not in data,'Duplicate road witness')
        data[ident]=(offset+progress,index)
    return data


def verify_clock(frames,folder):
    clock=read(folder/'clock.json')
    source=folder/'clock.csv.gz'
    require(clock['run']=='railF2' and clock['passed'] and sha(source)==clock['ledger'],'Clock ledger')
    with gzip.open(source,'rt',encoding='utf8',newline='') as stream:
        ledger=[(int(q['frame']),q['time']) for q in csv.DictReader(stream)]
    require(len(ledger)==clock['frames'],'Incomplete source clock')
    cursor=0
    last=-1
    for cut in table(folder/'cuts.csv'):
        a,b=int(cut['source_start']),int(cut['source_end_exclusive'])
        require(last<a<b<=len(ledger) and int(cut['start'])==cursor and
                int(cut['end_exclusive'])==cursor+b-a<=len(frames),'Invalid clip cut')
        for index in range(a,b):
            f=frames[cursor]
            require(int(f['frame'])==cursor and int(f['source_frame'])==index and
                    ledger[index]==(index,f['tick']),'Source frame clock mismatch')
            cursor+=1
        last=b-1
    require(cursor==len(frames)==read(folder/'highlight.json')['decoded'],'Incomplete clip')


def make(frames,base=E):
    verify_clock(frames,base/'film/railF2')
    road=base/'street/railF2'
    cohort=read(road/'cohort.json')
    require(sha(road/'linked_paths.csv')==cohort['paths'],'Source vehicle records')
    sel=read(road/'linked_witness.json')
    raw=table(road/'linked_witness.csv')
    require(source_hash(road)==sel['source'] and sha(road/'linked_witness.csv')==sel['extract']
            and len(raw)==sel['samples'],'Source body records')
    paths=table(road/'linked_paths.csv')
    positions={(r['vehicle'],int(r['t'])):r for r in paths}
    require(len(positions)==len(paths),'Duplicate vehicle clock')
    legs={}
    length=0.
    for i,r in enumerate(table(road/'strip.csv')):
        start,end=[(float(r[k+'x']),float(r[k+'z'])) for k in ('b','a')]
        size=float(r['length'])
        require(r['segment'] not in legs and r['slot']=='7' and int(r['section'])==i and
                r['positive']=='0' and start[0]<end[0] and
                abs(start[1]-end[1])<.0001 and abs(size-(end[0]-start[0]))<.005 and
                (i==0 or dist(start,prior)<.005),'Only the surveyed straight road')
        prior=end
        legs[r['segment']]=(length,start,size,i,r['lane_id'])
        length+=size
    require(len(legs)==4 and abs(length-328)<.02,'Unexpected route')
    samples=match(legs,raw,positions)
    linked=sorted([r for r in table(road/'vehicles.csv') if r['phase']=='borrowed' and r['linked']=='1'],
                  key=lambda r:int(r['first']))
    require(len(linked)==3 and cohort['summary']['went_west_outside']==[int(linked[1]['identity'])],
            'Changed passage or loop assignment')
    require(len({r['vehicle'] for r in linked})==3 and
            sum(int(r['samples']) for r in linked)==len(samples),'Unmatched observations')
    for row in linked:
        car=row['vehicle']
        witness=sorted((t,s,segment) for (v,t),(s,segment) in samples.items() if v==car)
        require(len(witness)==int(row['samples']) and set(v[2] for v in witness)==set(range(4))
            and all(positions[car,t]['identity']==row['identity'] and t%8==0 for t,_,_ in witness)
            and all(a[1]<=b[1] for a,b in zip(witness,witness[1:]))
            and witness[0][0]==int(row['first']) and witness[-1][0]==int(row['last'])
            and abs(witness[-1][1]-witness[0][1]-float(row['signed_m']))<.02,'Incomplete vehicle trace')
    # The display uses the latest completed eight-tick sample. A rejected or
    # missing reading at that exact slot hides the marker, even while passing.
    active={}
    together=[]
    seen=set()
    for k,frame in enumerate(frames):
        tick=floor(float(frame['tick'])/8)*8
        row=[samples.get((item['vehicle'],tick)) for item in linked]
        if not any(row):continue
        require(frame['state']=='3','Marker outside open lane')
        active[str(k)]=[tick]+[round(v[0],1) if v else None for v in row]
        seen.update((car['vehicle'],tick) for car,v in zip(linked,row) if v)
        if all(row) and len(set(v[1] for v in row))==1:
            together.append((abs(sum(v[0] for v in row)/3-length/2),k))
    require(seen==set(samples) and together,'Film leaves out measurements')
    return dict(active=active,span=round(length),marks=[round(q[0],1) for q in list(legs.values())[1:]],
                focus=min(together)[1],counts=[int(v['samples']) for v in linked])


if __name__=='__main__':
    if sys.argv[1:]==['--write']:export()
    result=make(table(E/'film/railF2/frame_map.csv'))
    print(result['counts'],result['marks'],result['focus'],result['active'][str(result['focus'])])
