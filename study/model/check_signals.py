"""Independent signal check from raw trips, including all 5^5 paired launch draws."""
from pathlib import Path
import csv,json,itertools
from collections import defaultdict
r=Path(__file__).resolve().parents[1]


def check():
    s=json.loads((r/'results/summary.json').read_text(encoding='utf8'))
    total=0
    for family in ['lights','load']:
        raw=defaultdict(list)
        for folder in sorted((r/'data/lights').glob(family+'[1-5]')):
            with (folder/'trips.csv').open(encoding='utf-8-sig') as f:
                for z in csv.DictReader(f):
                    scene=z['scene']
                    label=scene.split('_')[-1] if family=='load' else ('balanced' if scene=='balanced' else '108')
                    raw[label,z['rule'],folder.name].append((int(z['spawn'])-int(z['request']),int(z['finish'])-int(z['spawn'])))
                    total+=1
        for label in sorted(set(k[0] for k in raw)):
            case=s['lights']['balanced'] if label=='balanced' else s['lights']['peaks'] if label=='108' else s['loads'][label]['peaks']
            fh={}
            for policy,outcome in case.items():
                rows=[raw[label,policy,family+str(j)] for j in range(1,6)]
                n=sum(map(len,rows))
                before=[sum(x[0] for x in lst) for lst in rows]
                after=[sum(x[1] for x in lst) for lst in rows]
                if n!=outcome['n'] or abs(sum(before)/n-outcome['wait'])>1e-8 or abs(sum(after)/n-outcome['road'])>1e-8 or abs((sum(before)+sum(after))/n-outcome['mean'])>1e-8:raise ValueError((policy,label))
                fh[policy]=[list(map(sum,zip(before,after))),after]
            for index in (0,1):
                ratios=[]
                # Use nearest rank at 2.5% and 97.5%.
                for draw in itertools.product(range(5),repeat=5):
                    a,b=[sum(fh[p][index][j] for j in draw) for p in ['fixed','aware']]
                    ratios.append(100*(1-b/a))
                ratios.sort()
                key='road_vs_fixed' if index else 'vs_fixed'
                est=case['aware'][key]
                observed=100*(1-sum(fh['aware'][index])/sum(fh['fixed'][index]))
                if abs(observed-est['gain'])>1e-8 or len(ratios)!=3125:
                    raise ValueError('Inconsistent paired estimate')
                print(label,key,'estimate',round(est['gain'],3),'3125 exact draws',round(ratios[78],3),round(ratios[3046],3),'reported',round(est['lo'],3),round(est['hi'],3))
    if total!=155520:raise ValueError('Incomplete signalized sample')
    print("Checked",total,"signalized trips from raw records")


if __name__=='__main__':
    check()
