"""Run a small deterministic sample of the traffic models and compare every output field."""
from pathlib import Path
import argparse
import csv
import hashlib
import subprocess
import tempfile

import field_replay as f
import plans
import quarter_hour
import region

ROOT = plans.ROOT
OUT = ROOT/'study/results'


def same(tag, original, rerun, rows):
    source = list(plans.read(original))
    for data in rerun:
        record = {key:str(value) for key,value in data.items()}
        if source.count(record)!=1:
            raise ValueError(f'Field mismatch or ambiguous reference for {tag} {record}')
        signature = '\n'.join(k+'='+record[k] for k in sorted(record))
        rows.append(dict(experiment=tag,key=source.index(record)+1,
                         field_count=len(record),sha256=hashlib.sha256(signature.encode()).hexdigest()))
    print(tag,len(rerun),'exact repeats',flush=True)


def run(dest):
    records=[]
    with tempfile.TemporaryDirectory() as folder:
        road=Path(folder)/'road.net.xml'
        pilot=f.pilot
        subprocess.run(['netconvert','-n',str(pilot.HERE/'road.nod.xml'),'-e',str(pilot.HERE/'road.edg.xml'),
                        '--no-turnarounds','-o',str(road)],check=True)
        f.init(road.read_bytes())
        quarter_hour.init(road.read_bytes())
        rows=[]
        for scenario in pilot.SCENES:
            for seed in (11,12):
                trips=pilot.demand(scenario,seed)
                xml=pilot.routes(trips).encode()
                path=road.with_name('vehicles.rou.xml')
                path.write_bytes(xml)
                for p in pilot.POLICIES:
                    row=dict(scene=scenario,seed=seed,policy=p,demand_sha256=hashlib.sha256(xml).hexdigest())
                    row.update(pilot.run(road,path,trips,seed,p))
                    rows.append(row)
        same('pilot',pilot.HERE/'runs.csv',rows,records)
    for tag,m,shapes in (('replay',10,('uniform',)),('november',11,('uniform','pulse')),
                         ('ten',11,('inbound10',))):
        rows=[]
        for job in f.jobs(m):
            if (job[0],int(job[1][-2:]),job[2]) in {('27',1,8),('27',3,8),('28',14,17)}:
                for shape in shapes:
                    rows.extend(f.run((job,shape)))
        same(tag,OUT/(tag+'.csv'),rows,records)
    for tag,greens,seed in (('region',[14],301),('signal-train',[14,16,20],381),
                            ('signal-eval',[14,16,20],401)):
        rows=[]
        for g in greens:
            net=region.make_net(g)
            if tag=='region':
                for scenario in region.SCENES:
                    rows.extend(region.simulate((scenario,seed),network=net))
            else:
                run_rows=region.simulate(('side',seed),rules=('fixed','region'),network=net)
                rows.extend(dict(side_green=g,**r) for r in run_rows)
        same(tag,OUT/(tag+'.csv'),rows,records)
    rows = [row for job in list(quarter_hour.jobs())[:2] for row in quarter_hour.run(job)]
    same('quarter',OUT/'quarter.csv',rows,records)
    if len(records)!=97:
        raise ValueError('Incomplete set of repeats')
    with dest.open('x',encoding='utf8',newline='') as file:
        output=csv.DictWriter(file,fieldnames=list(records[0]),lineterminator='\n')
        output.writeheader()
        output.writerows(records)
    print(len(records),'rows reproduced')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=Path)
    args=ap.parse_args()
    if args.output.exists():
        ap.error("Choose an unused file name")
    run(args.output)
