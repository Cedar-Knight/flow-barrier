"""Rebuild both decision histories and measure directional stock error."""
from shadow_check import CADENCE,DATA,HERE,ROOT,TABLE,FIELDS,BASE,rows,read,single,ensure,reference,window,votes,scores,fingerprint
import argparse
from bisect import bisect_right
from collections import defaultdict
from statistics import mean
import io
import csv
import json

INPUT=DATA/'motion.csv'
DETAIL=DATA/'alternatives.csv'
PROOF=DATA/'alternatives.json'


def compare(data):
    output={'polls':len(data),'changes':sum(r['base']!=r['slow'] for r in data)}
    for field in ('base','slow'):
        history=[dict(proposed=r[field],reference=r['ref'],usable=1,review=0,reviewed=r[field]) for r in data]
        q=scores(history)
        output[field]=dict(stock_mae=mean(abs(r[field+d]-r['ref'+d]) for r in data for d in ('_f','_b')),
                           active=q['active'],**q['actual'])
    output['lost_matches']=sum(r['base']==r['ref']!=r['slow'] for r in data)
    output['new_matches']=sum(r['slow']==r['ref']!=r['base'] for r in data)
    return output


def evaluate(binary):
    history=defaultdict(list)
    for r in rows(INPUT):history[r['clip']].append(r)
    original={(e['clip'],int(e['frame'])):e for e in rows(DATA/'camera.csv')}
    official={(e['clip'],int(e['t'])):e for e in rows(TABLE)}
    expected={prefix+f'{i:02d}' for prefix in ('garden','crew','dam') for i in range(1,6)}
    ensure(set(history)==expected,'unexpected clips')
    all_rows=[]
    edits=0
    for key,items in sorted(history.items()):
        times=[float(d['time']) for d in items]
        clock=list(rows(BASE/'corpus/camera'/key/'mount.csv'))
        ensure(len(times)==896 and times==[float(v['time']) for v in clock]
            and all(a<b for a,b in zip(times,times[1:])),'motion clock')
        stock=reference(key,times)
        old=-1
        records={}
        for j,r in enumerate(items):
            ensure(j==int(r['frame']) and old<=int(r['edits']),'observation count')
            old=int(r['edits'])
            a,b=[tuple(single(r[k+'_'+h]) for h in FIELDS[:-1])+(0.,) for k in ('base','slow')]
            ensure(a[:6]==b[:6] and a[10:13]==b[10:13],'counts modified')
            for k in (3,4,5):
                ensure(abs(sum(a[l]*a[l+k-3] if k!=3 else a[l] for l in (6,13))-
                       sum(b[l]*b[l+k-3] if k!=3 else b[l] for l in (6,13)))<1e-4,'volume drift')
            if not key.startswith('garden'):
                v=original.pop((key,j))
                ensure(a[:-1]==tuple(single(v[h]) for h in FIELDS[:-1]),'original tracking mismatch')
            records[j]=a,b
        edits+=old
        stamps=list(range(CADENCE,int(times[-1])+1,CADENCE))
        panels=[[],[],[]]
        block=[]
        for t in stamps:
            j=bisect_right(times,t)-1
            row=dict(clip=key,t=t,frame=j)
            for series,field,data in zip(panels,('base','slow','ref'),(*records[j],window(times,stock,j))):
                series.append((t,times[j],data))
                row[field+'_f'],row[field+'_b']=data[6],data[13]
            block.append(row)
        for field,series in zip(('base','slow','ref'),panels):
            for row,(valid,target,note) in zip(block,votes(series,binary),strict=True):
                ensure(valid,'invalid local vote')
                row[field]=target
        if not key.startswith('garden'):
            for row in block:
                v=official.pop((key,row['t']))
                ensure((row['base'],row['ref'])==(int(v['proposed']),int(v['reference'])),'different decision')
        all_rows.extend(block)
    ensure(not original and not official,'missed data')
    buf=io.StringIO(newline='')
    wr=csv.DictWriter(buf,fieldnames=list(all_rows[0]),lineterminator='\n')
    wr.writeheader()
    wr.writerows(all_rows)
    categories={'development':lambda k:k.startswith('garden'),'prior_test':lambda k:not k.startswith('garden'),
                'blind':lambda k:k in ('dam03','dam05')}
    report={label:compare([r for r in all_rows if test(r['clip'])]) for label,test in categories.items()}
    report.update(edited_observations=edits,clips={key:compare([r for r in all_rows if r['clip']==key]) for key in sorted(expected)},
                  files={f.name:fingerprint(f) for f in (INPUT,DATA/'camera.csv',TABLE,HERE/'direction.py',
                          HERE/'shadow_check.py',HERE/'direction_check.py')},compiled_evaluations=3*len(all_rows))
    return report,buf.getvalue().encode('ascii')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true')
    p.add_argument('--compiled',action='store_true')
    a=p.parse_args()
    ensure(not a.write or a.compiled,'verify compiled policy before recording')
    proof,detail=evaluate(ROOT/'build/regional/sight/Trace.exe' if a.compiled else None)
    if a.write and not DETAIL.is_file():
        with DETAIL.open('xb') as f:f.write(detail)
    ensure(detail==DETAIL.read_bytes(),'different rows')
    proof['files'][DETAIL.name]=fingerprint(DETAIL)
    if a.write and not PROOF.is_file():
        with PROOF.open('x',encoding='utf8',newline='\n') as f:json.dump(proof,f,sort_keys=True,indent=2);f.write('\n')
    ensure(read(PROOF)==proof,'different estimates')
    for k in ('development','prior_test','blind','edited_observations'):print(k,proof[k])
