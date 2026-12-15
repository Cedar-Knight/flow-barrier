"""Recompute every displayed rate directly from disjoint samples."""
import csv
import json
import hashlib
import math

def check(c,why):
    if not c:raise ValueError(why)

def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def rebuild(raw,observed,series):
    n=len(raw)//2
    check(n==256 and len(raw)==2*n and len(observed)==4*n,'Bad direction grid')
    lookup={(int(r['arm']),int(r['step']),int(r['side'])):r for r in observed}
    check(len(lookup)==len(observed),'Repeated directional readback')
    empty=0
    labels=[None]*4
    for side in range(2):
        bins=raw[n*side:n*(side+1)]
        check(all(int(b['arm'])==side and int(b['hi'])==(idx+1)*128 for idx,b in enumerate(bins)),'Direction clock')
        for d,key in enumerate(('gaining','giving','unknown')):
            values=[(int(v[key]),int(v[key+'_stop'])) for v in bins]
            check(all(a>=b>=0 for a,b in values),'Invalid stop count')
            check([sum(a) for a in zip(*values)]==series[side][2*d:2*d+2],'Direction totals')
            if d==2:continue
            for i in range(n):
                data=values if i==n-1 else values[i:i+2]
                total,slow=[sum(a) for a in zip(*data)]
                r=lookup[side,i,d]
                check([int(r['samples']),int(r['near'])]==[total,slow],'Displayed bin mismatch')
                if total<8:
                    empty+=1
                    check(r['label']=='—','Low sample percentage')
                else:
                    label=r['label']
                    check(label.endswith('%') and abs(float(label[:-1])-100*slow/total)<=.00500001 and
                          len(label.split('.')[-1])==3,'Displayed rate')
                if i==n-1:labels[d*2+side]=r['label']
    return dict(cells=len(lookup),missing=empty,labels=labels)

def verify(pair,source,screen,names):
    spec=json.loads((pair/'directions.json').read_text())
    check(spec['names']==names and spec['bin_ticks']==128 and spec['min_samples']==8 and
          spec['file']==digest(pair/'directions.csv') and spec['samples']==digest(source/'samples.csv'),'Stale direction series')
    samples={(r['run'],r['zone']):r for r in read(source/'samples.csv') if r['phase']=='all'}
    totals=[[int(samples[name,k][m]) for k in ('priority','opposite','direction_unassigned') for m in
            ('vehicle_samples','near_stop_samples')] for name in names]
    check(totals==spec['totals'] and all(sum(totals[i][s::2])==int(samples[name,'corridor'][field])
          for i,name in enumerate(names) for s,field in enumerate(('vehicle_samples','near_stop_samples'))),
          'Corridor and direction source totals')
    result=rebuild(read(pair/'directions.csv'),read(screen/'direction-check.csv'),totals)
    result.update(file=spec['file'],display=digest(screen/'direction-check.csv'),details=digest(pair/'directions.json'))
    return result

def inspect(folder,out,base,names,log,indices=range(6)):
    import cv2
    import numpy as np
    import shutil
    key=names[1]+'-'+names[0]
    pair=base/'view'/key
    answer=verify(pair,base/'street'/key,folder,names)
    check(answer['file']==digest(folder/'directions.csv') and
          'Directional summary '+' '.join(answer['labels']) in log,'Wrong active direction panel')
    min_pixels=[]
    check(len(indices)==6 and len(set(indices))==6,'Need six comparison views')
    for i in indices:
        pic=cv2.imread(str(folder/f'view-{i}.png'))
        check(pic is not None and pic.shape==(900,1600,3),'Directional screenshot size')
        # Interior samples in the four numerical cells of the lower panel.
        for arm in range(2):
            for side in range(2):
                x=round((28+115+107*arm)*5/6)
                y=round((38+739+30*side)*5/6)
                cell=pic[y:y+25,x:x+86]
                count=int(np.count_nonzero(cell.max(axis=2)>175))
                check(count>=30,'Empty numerical label')
                min_pixels.append(count)
    answer['faintest_ink_pixels']=min(min_pixels)
    shutil.copyfile(folder/'direction-check.csv',out/'direction-check.csv')
    return answer
