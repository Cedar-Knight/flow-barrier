"""Offline stress check. Pixel contrast against the recorded no-traffic pass.

This does not supply a runtime feature or remove any crossing from the score.
For each proof, sample the difference at the recorded silhouette and then
at shifted silhouettes. Exclude pixels covered by a different slot from
the translated negative control and report its pixel denominator.
"""
from collections import Counter
import argparse
from pathlib import Path
import json
import numpy as np
from prepare import WORK,body_rows,audit_root
from labels import raw,identifiers
from records import rows,digest,write_csv,check,to_json


def inspect(key,corpus):
    p=corpus/'score'/key
    entry=json.loads((p/'summary.json').read_text())
    src=WORK/audit_root(corpus,key)/key
    modes={k:raw(src,k,entry['frames']) for k in ('rgb','id')}
    checks=raw(src,'checks',entry['proof_frames'])
    parts={}
    for r in rows(p/'proof.csv'):
        parts[int(r['frame']),int(r['slot'])]=r
    people={(int(r['frame']),int(r['slot'])):r for r in body_rows(p/'bodies.csv.gz')
            if (int(r['frame']),int(r['slot'])) in parts}
    results=[]
    for i,frame in enumerate(rows(src/'frames.csv')):
        x=int(frame['proof'])
        if x<0:continue
        mask=identifiers(modes['id'][i],215)
        delta=np.max(np.abs(modes['rgb'][i].astype(np.int16)-checks[x]),axis=2)
        for k in np.unique(mask):
            if k==0:continue
            r=people[i,int(k)]
            proof=parts[i,int(k)]
            yy,xx=np.nonzero(mask==k)
            val=delta[yy,xx]
            signals=[int(np.count_nonzero(val>threshold)) for threshold in (0,1,2,4,8)]
            check(len(val)==int(r['pixels']) and signals[3]==int(proof['changed']),'reference pass alignment')
            shifted=Counter()
            for step in (3,25):
                for dx,dy in ((step,0),(-step,0),(0,step),(0,-step)):
                    x2=xx+dx;y2=yy+dy
                    ok=(x2>=0)&(x2<640)&(y2>=0)&(y2<360)
                    x2=x2[ok];y2=y2[ok]
                    ids=mask[y2,x2]
                    ok=(ids==0)|(ids==k) if step==3 else ids==0
                    d=delta[y2[ok],x2[ok]]
                    shifted[step,'n']+=len(d)
                    shifted[step,'hits']+=int(np.count_nonzero(d>4))
            z=float(r['z'])
            group='control' if 14<=z<40 and abs(float(r['x']))<=12 else 'distant' if z>=40 else 'other'
            results.append((key,i,k,r['track'],r['role'],r['keep'],r['eligible'],1-int(frame['night']),group,
                            z,len(val),*signals,*[shifted[step,j] for step in (3,25) for j in ('hits','n')]))
    check(len(parts)==len(results),'missing proof')
    return results


FIELDS='sequence frame slot track role keep eligible day group z area gt0 gt1 gt2 gt4 gt8 offset3 n3 offset25 n25'.split()


def summarize(batch):
    ans={}
    for group in ('all','control','distant','other'):
        eligible=[r for r in batch if int(r[5]) and (group=='all' or r[8]==group)]
        nums=dict(zip(FIELDS[10:],map(sum,zip(*(r[10:] for r in eligible)))))
        if not nums:continue
        ratios={k:round(nums[k]/nums['area'],5) for k in FIELDS[11:16]}
        for i in (3,25):ratios['offset'+str(i)]=round(nums['offset'+str(i)]/max(1,nums['n'+str(i)]),5)
        ans[group]=dict(objects=len(eligible),no_change=sum(v[11]==0 for v in eligible),
              weak=sum(v[14]<.05*v[10] for v in eligible),counts=nums,rate=ratios)
    return ans


def run(names,out):
    out.mkdir(parents=True,exist_ok=False)
    table=[];stats={}
    for key in names:
        data=inspect(key,WORK/'corpus')
        table.extend(data)
        stats[key]=summarize(data)
        print(key,len(data),stats[key].get('control',{}).get('rate'),flush=True)
    write_csv(out/'bodies.csv',FIELDS,table)
    to_json(out/'results.json',dict(clips=stats,overall=summarize(table),digest=digest(out/'bodies.csv')))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('tag')
    cli.add_argument('keys',nargs='+')
    opts=cli.parse_args()
    run(opts.keys,WORK/'contrast'/opts.tag)
