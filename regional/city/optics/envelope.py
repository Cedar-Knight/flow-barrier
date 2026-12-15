"""Pool only declared sweeps. Keep the full opportunity denominator on missing frames."""
from collections import defaultdict
import json
from metrics import EVID,check,rows,save,pct

def group(row):
    key=row['run']
    if key in ('speed02','speed03','speed04'):
        check(row['budget']==row['locations'] and row['capture']=='0' and row['tracker']=='Persistent','Changed live sweep')
        return 'unpaced_sweep'
    if key in ('pace02','pace03'):
        check(row['budget']==row['locations'] and row['capture']=='40' and row['tracker']=='Median','Changed paced sweep')
        return 'paced_40'
    return key

def combine(table,decisions):
    joined=defaultdict(list)
    index={(r['run'],r['block']):r for r in decisions}
    for b in table:
        key=b['run'],b['block']
        check(key in index,'Duplicate block or missing decision record')
        d=index.pop(key)
        check(d['budget']==b['budget'],'Changed station count')
        check(int(d['valid'])+int(d['no_reading'])==int(d['windows']),'Unaccounted observation')
        check(sum(int(d[k]) for k in ['correct_active','neutral_misses','reverse_calls','unavailable_active'])==int(d['active_all']),
              'Active vote accounting')
        joined[group(b),int(b['budget'])].append((b,d))
    check(not index,'Orphan decision record')
    final=[]
    for (setting,n),records in sorted(joined.items()):
        timing,results=zip(*records)
        def tot(k):return sum(int(r[k]) for r in timing)
        observations={k:sum(int(r[k]) for r in results) for k in
            ('windows','valid','no_reading','active_all','correct_active','neutral_misses','reverse_calls','unavailable_active',
             'false_actions','agreement','ref_pairs','rgb_pairs')}
        def avg(k):
            den=observations['valid']
            return round(sum(int(r['valid'])*float(r[k]) for r in results if int(r['valid']))/den,4) if den else None
        speed=[float(b['ticks_per_s']) for b in timing]
        final.append(dict(group=setting,budget=n,blocks=len(timing),runs=' '.join(sorted({b['run'] for b in timing})),
            distinct_min=min(int(b['locations']) for b in timing),usable=tot('usable'),expected=tot('expected'),
            available_pct=pct(tot('usable'),tot('expected')),concurrent=tot('concurrent_all'),polls=tot('opportunities'),
            concurrent_pct=pct(tot('concurrent_all'),tot('opportunities')),wall_min_tps=min(speed),wall_max_tps=max(speed),
            pooled_tps=round(tot('ticks')/sum(float(b['wall_s']) for b in timing),3),
            slowest_block_p95_age=max((float(b['age_p95']) for b in timing if b['age_p95']),default=None),
            **observations,agreement_valid_pct=pct(observations['agreement'],observations['valid']),
            active_recall_pct=pct(observations['correct_active'],observations['active_all']),
            counts_mae=avg('counts_mae'),stock_mae=avg('stock_mae')))
    return final

def build(folder):
    table=combine(list(rows(folder/'blocks.csv')),list(rows(folder/'accuracy.csv')))
    records=json.loads((folder/'audit.json').read_text())
    cost=[]
    for name,rec in sorted(records.items()):
        desktop=rec['desktop']
        worker=rec['worker_cpu_ms']
        if name not in ('eye01','pace01'):
            check(len(worker)==rec['workers']==len(rec['devices']),'Worker resource log')
        cost.append(dict(run=name,game_s=desktop['elapsed_s'],game_cpu_s=desktop['cpu_seconds'],
            cores_mean=round(desktop['cpu_seconds']/desktop['elapsed_s'],3),peak_working_set_mb=desktop['working_set_peak_mb'],
            workers=rec['workers'],worker_cpu_s=round(sum(worker)/1000,3) if worker else None,
            process_renderer=rec['renderer'],workers_on=' | '.join(rec['devices']),in_flight_at_exit=rec['blocked_at_end']))
    save(folder,'cost.csv',cost)
    save(folder,'envelope.csv',table)
    return table

if __name__=='__main__':
    for v in build(EVID/'eyes'):
        print(v['group'],v['budget'],v['available_pct'],v['concurrent_pct'],v['pooled_tps'],
              v['correct_active'],v['active_all'],v['unavailable_active'])
