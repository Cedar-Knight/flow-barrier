"""Rebuild the exact paired SUMO request XML from public counts and synthetic seeds offline."""
from collections import Counter
import argparse
import csv
import hashlib
from pathlib import Path
import field_replay as field
import plans
import quarter_hour as quarter
import region

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'study/results'
pilot = field.pilot


def source_files(second=None):
    manifest=OUT/'source-checks.csv'
    records=[]
    names=('mta-hourly.csv','mta-check.csv','nov-hourly.csv','nov-check.csv','nov-ten.csv','bqe.csv')
    for name in names:
        path=ROOT/'study/data'/name
        original=path.read_bytes()
        raw=hashlib.sha256(original).hexdigest()
        copy=raw
        if second is not None:
            candidate=second/name
            if candidate.resolve()==path.resolve():
                raise ValueError('Use a separate copy')
            copy=hashlib.sha256(candidate.read_bytes()).hexdigest()
            if raw!=copy:
                raise ValueError('A source changed. Keep the original and inspect '+name)
        dataset='7ym2-wayt' if name=='bqe.csv' else 't6yz-b64h' if name=='nov-ten.csv' else 'ebfx-2m7v'
        records.append(dict(file=name,dataset=dataset,rows=str(sum(1 for r in plans.read(path))),
                            size=str(len(original)),sha256=raw,check_copy_sha256=copy))
    if second is not None and not manifest.exists():
        with manifest.open('x',encoding='ascii',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(records)
    if list(plans.read(manifest))!=records:
        raise ValueError('Check count-source fingerprints')
    print('Matched six count-source fingerprints')


def verify(path, plans_by_key, key):
    seen = set()
    count = 0
    for row in plans.read(path):
        k = key(row)
        if plans_by_key[k] != (int(row['requested']),row['demand_sha256']):
            raise ValueError(f"Demand mismatch in {path.name} {k}")
        seen.add(k)
        count+=1
    if seen!=set(plans_by_key):
        raise ValueError('Missing demand schedule')
    print(path.name,len(seen),'schedules',count,'results')
    return count


def digest(trips, linked=False):
    content = region.xml_routes(trips) if linked else pilot.routes(trips).encode()
    return len(trips),hashlib.sha256(content).hexdigest()


def repeats():
    counts={'pilot':18,'replay':9,'november':24,'ten':12,'quarter':6,
            'region':16,'signal-train':6,'signal-eval':6}
    sources={tag:list(plans.read(pilot.HERE/'runs.csv' if tag=='pilot' else OUT/(tag+'.csv')))
             for tag in counts}
    manifest=list(plans.read(OUT/'repeat-checks.csv'))
    if Counter(r['experiment'] for r in manifest)!=counts:
        raise ValueError('Repeat manifest coverage changed')
    seen=set()
    for entry in manifest:
        tag,index=entry['experiment'],int(entry['key'])
        if (tag,index) in seen or index<1:
            raise ValueError('Invalid rerun key')
        seen.add((tag,index))
        record=sources[tag][index-1]
        signature='\n'.join(k+'='+record[k] for k in sorted(record))
        if len(record)!=int(entry['field_count']) or hashlib.sha256(signature.encode()).hexdigest()!=entry['sha256']:
            raise ValueError(f'Rerun signature mismatch {tag} {index}')
    print('Matched',len(seen),'archived rerun signatures')


def check():
    source_files()
    repeats()
    checks = {(scene,k):digest(pilot.demand(scene,k)) for scene in pilot.SCENES for k in range(11,31)}
    def scene(row):
        return row['scene'],int(row['seed'])
    total=verify(pilot.HERE/'runs.csv',checks,scene)
    for name,month,shapes in (('replay',10,('uniform',)),('november',11,('uniform','pulse')),
                              ('ten',11,('inbound10',))):
        tests={}
        for job in field.jobs(month):
            for shape in shapes:
                trips = field.arrivals(job,shape)
                if shape == 'inbound10':
                    inbound=Counter(t//1200 for t,d,_ in trips if d=='in')
                    if [inbound[i] for i in range(6)]!=plans.allocation(*job[:4])[1]:
                        raise ValueError("Bin counts changed")
                    outbound=lambda seq:[x for x in seq if x[1]=='out']
                    if outbound(trips)!=outbound(field.arrivals(job,'uniform')):
                        raise ValueError("Outbound schedule changed")
                tests[job[:3]+(job[6],shape)] = digest(trips)
        total += verify(OUT/f'{name}.csv',tests,lambda r:(r['site'],r['date'],int(r['hour']),
                            int(r['seed']),r.get('shape','uniform')))
    tests={}
    for job in quarter.jobs():
        day,start,minutes,flows,seed=job
        trips=quarter.arrivals(job)
        if minutes==15:
            bins=Counter((d,t//1800) for t,d,_ in trips)
            for i,d in enumerate(pilot.DIRECTIONS):
                if [bins[d,q] for q in range(16)]!=flows[i]:
                    raise ValueError('DOT quarter totals changed')
        tests[day,start,minutes,seed]=digest(trips)
    total += verify(OUT/'quarter.csv',tests,lambda r: (int(r['date'][-2:]),int(r['start']),
                                                     int(r['minutes']),int(r['seed'])))
    for name,scenes,seeds in (('region',region.SCENES,range(301,321)),('signal-train',('side',),range(381,386)),
                              ('signal-eval',('side',),range(401,421))):
        tests = {(tag,k):digest(region.traffic(tag,k),True) for tag in scenes for k in seeds}
        total += verify(OUT/f'{name}.csv',tests,scene)
    print('Verified',total,'result rows against rebuilt demand')


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--compare-sources',type=Path)
    arg=cli.parse_args()
    if arg.compare_sources:
        source_files(arg.compare_sources)
    else:
        check()
