"""Rebuild each reduced network and cross-check it against frozen game samples."""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import tempfile

from records import check, rows, write_csv, read_vehicles, validate, digest, to_json, TABLES
from roadnet import Graph, audit_static
from flows import evaluate
from pack import DYNAMIC

HERE=Path(__file__).resolve().parents[1]
CITIES=('fix','ferry','garden','crew','dam')


def original(path):
    m=json.loads((path/'manifest.json').read_text(encoding='utf8'))
    for name,h in m['files'].items():
        check(digest(path/name)==h,'File hash '+name)
    for k in TABLES:
        start=path/(k+'.csv')
        end=path/(k+'-end.csv')
        if end.exists():
            a,b=list(rows(start)),list(rows(end))
            if k=='turns':
                a.sort(key=lambda x:tuple(x.values()))
                b.sort(key=lambda x:tuple(x.values()))
            check(len(a)==len(b),'Road count changed')
            flags=0
            for l,r in zip(a,b):
                if k=='segments':
                    diff=int(l.pop('flags'))^int(r.pop('flags'))
                    check(not diff&~DYNAMIC,'Restriction changed')
                    flags+=bool(diff)
                check(l==r,'Static property changed')
            check(flags==m['dynamic_changes'][k].get('flags',0),'Dynamic flag count')
    cars=read_vehicles(path)
    check(hashlib.sha256(cars).hexdigest()==m['binary_sha256'],'Binary reconstruction')
    check(validate(path,cars)==m['vehicles'],'Lifecycle census mismatch')
    with gzip.open(path/'signals.csv.gz','rt',encoding='utf8',newline='') as f:
        phase_counts=Counter((int(r['node']),int(r['segment'])) for r in csv.DictReader(f))
        check(all(v==m['vehicles']['end']//16+1 for v in phase_counts.values()),'Missing light sample')
    return m


def error_rows(city,static,dynamic):
    for k in ('ordinary','including_relaxed'):
        yield city,k+'_reachability',static[k]['pairs'],static[k]['reachability_errors'],'pairs','exact'
        yield city,k+'_max_cost',static[k]['reachable'],static[k]['max_cost_error_us'],'microseconds','exact'
    yield city,'unmapped_lane_ids',static['lanes'],static['lanes']-static['lanes_kept'],'lanes','exact'
    yield city,'boundary_flow_l1',dynamic['input_crossings']+dynamic['output_crossings'],dynamic['boundary_flow_l1'],'crossings','reconstruction'
    yield city,'observed_time_l1',dynamic['measured_spans'],dynamic['travel_time_l1'],'game frames','reconstruction'
    yield city,'near_stop_location_l1',static['directed'],dynamic['stop_cell_l1'],'observations','reconstruction'
    yield city,'mean_travel_error',dynamic['forecast_count'],dynamic['forecast_mae_frames'],'game frames','second half forecast'
    yield city,'p95_travel_error',dynamic['forecast_count'],dynamic['forecast_p95_frames'],'game frames','second half forecast'


def check_export(g,out):
    seen=set()
    for r in rows(out/'lane-map.csv'):
        i=int(r['lane'])
        check(i in g.lanes and i not in seen,'Lane absent or duplicated')
        seen.add(i)
        a=g.lanes[i]
        check((int(r['segment']),int(r['slot']),int(r['a']),int(r['b']))==(a.segment,a.slot,a.a,a.b),'Bad lane reference')
        check((int(r['edge']),int(r['order']))==g.placement[g.by_id[i]] and
              int(r['free_us'])==a.cost and int(r['storage'])==a.space,'Bad lane metric')
    check(seen==set(g.lanes),'Lost lane in published map')
    merged=Counter((int(r['source']),int(r['via']),int(r['target']),r['type'],int(r['distance']),int(r['group']))
                   for n in ('turns','internal') for r in rows(out/(n+'.csv')))
    check(merged==Counter(g.turns),'Lane transition changed')
    junctions={int(r['node']) for r in rows(out/'nodes.csv')}
    check(all(not v.lights or v.id in junctions for v in g.nodes.values()),'Missing signal')
    check(junctions==g.pin,'Wrong surviving nodes')
    check(sum(int(r['storage']) for r in rows(out/'edges.csv'))==sum(l.space for l in g.lanes.values()),'Lost storage')


def run_one(args):
    city,root,out=args
    src=root/city
    tag=original(src)
    g=Graph(src)
    target=out/city
    print(city,'start',len(g.cells),'directed cells',len(g.edges),'chains',flush=True)
    g.dump(target)
    check_export(g,target)
    a=audit_static(g)
    b=evaluate(g,src,target)
    check(b['measured_spans']>0,'No continuous trajectories')
    summary=dict(city=city,scenario=tag['scenario'],sample=tag['vehicles'],network=a,observed=b)
    to_json(target/'audit.json',summary)
    print(city,'verified',b['measured_spans'],'timed spans, hotspot',b['hot_segment'],flush=True)
    return summary


def run(names,root,out,workers):
    out.mkdir(parents=True,exist_ok=True)
    tasks=[(c,root,out) for c in names]
    if workers>1:
        with ProcessPoolExecutor(max_workers=workers) as pool:results=list(pool.map(run_one,tasks))
    else:results=list(map(run_one,tasks))
    check(len({digest(root/c/'segments.csv') for c in names})==len(names),'Duplicate city network')
    write_csv(out/'errors.csv','city test n error unit comparison',
              (r for s in results for r in error_rows(s['city'],s['network'],s['observed'])))
    write_csv(out/'cities.csv','city scenario raw_nodes nodes segments directed_cells edges signal_nodes lanes turns active_observations valid_lane_samples monitored_vehicles followed_next route_changes new_next complete_spans hottest_segment',
              ((s['city'],s['scenario'],*(s['network'][k] for k in ('nodes','retained','segments','directed','edges','signals','lanes','turns')),
                s['sample']['observations'],s['observed']['mapped'],s['sample']['generations'],
                *(s['observed'][k] for k in ('followed_planned_next','other_path_changes','replaced_with_different_next','measured_spans','hot_segment')))
               for s in results))
    return results


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,default=HERE/'data')
    ap.add_argument('--output',type=Path,default=HERE/'maps')
    ap.add_argument('--maps',nargs='+',default=CITIES)
    ap.add_argument('--workers',type=int,default=3)
    ap.add_argument('--verify',action='store_true')
    a=ap.parse_args()
    if a.verify:
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            run(a.maps,a.root,base,a.workers)
            for item in base.rglob('*'):
                if item.is_file() and (len(a.maps)==len(CITIES) or item.parent!=base):
                    check(digest(item)==digest(a.output/item.relative_to(base)),'Export differs '+str(item.relative_to(base)))
        print('All evaluated graph files match the frozen exports.')
    else:
        run(a.maps,a.root,a.output,a.workers)


if __name__=='__main__':main()
