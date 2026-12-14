"""Aggregate externally audited demand-to-exit totals across matching seeds."""
from collections import defaultdict
from pathlib import Path
import csv
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'control'))
from summarize import interval
from records import rows,write_csv,check


def totals(folder):
    grouped=defaultdict(list)
    for r in rows(folder/'paired.csv'):
        for group in ['all',r['map'],'event_'+r['scene']]:
            grouped[group,r['mode'],r['sites']].append(r)
    report=[]
    for (group,mode,policy),items in sorted(grouped.items()):
        def total(k):return sum(int(q[k]) for q in items)
        def change(k,j):return round(100*(total(k)/total(j)-1),5)
        def risk(key):return sum(float(q[key])>10 for q in items)
        saves=[int(q['baseline_s'])-int(q['actual_s']) for q in items]
        lo,hi=interval([dict(seed=int(row['seed']),fixed_s=int(row['baseline_s']),saved_s=s)
                        for row,s in zip(items,saves)])
        result=[group,mode,policy,len(items),total('n'),total('baseline_s'),total('actual_s'),
                -change('actual_s','baseline_s'),lo,hi,change('donor_s','donor0_s'),
                risk('donor_pct'),risk('side_pct'),max(float(q['donor_pct']) for q in items),
                sum(float(q['donor_pct'])>50 for q in items),sum(s<0 for s in saves),sum(s>0 for s in saves),
                total('changes'),total('aborts'),total('borrowed'),total('remaining')]
        report.append(result)
        if group=='all':print(f'{mode:10s} {policy:6s} {result[7]:6.2f}% {result[10]:+.2f}%',
              'tails',*result[11:15],'loss,win',*result[15:17],'swaps',result[17])
    fields='group mode policy cases n baseline_s actual_s saved_pct lo hi donor_mean_cost_pct donor_over10 side_over10 worst_pct donor_over50 losses wins changes aborts borrowed remaining'
    write_csv(folder/'overview.csv',fields,report)


if __name__=='__main__':totals(Path(sys.argv[1]))
