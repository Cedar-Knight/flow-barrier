"""Audit local road-template height samples and prop decal classification."""
from hashlib import sha256
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture_ledger import check,table,lookup,read,SITES


def elevation(records):
    blocks={(r['object'],int(r['resolution']),int(r['column'])):r for r in records}
    categories={k[0] for k in blocks}
    check('control' in categories and len(categories)>1 and categories<=set(['control','built','template']),
          'Road or reference missing')
    check(set(blocks)=={(tag,n,i) for tag in categories for n in (512,1024) for i in range(-62,63)}
          and len(records)==len(blocks),'Cross section coverage')
    for (tag,n,i),r in blocks.items():
        full=n*n//8192
        hits=int(r['hit'])
        check(abs(float(r['offset_m'])-i*.125)<1e-6 and 0<=hits<=full,'Bad sample or width')
        if hits:
            a,b,c=[int(r[k]) for k in ('low_mm','median_mm','high_mm')]
            check(-500<=a<=b<=c<=510 and all(q%10==0 for q in (a,b,c)),'Height order')
        if tag=='control' and abs(i) not in (20,60):
            if abs(i)>60:check(hits==0,'Out of bounds reference')
            else:
                target=-300 if i< -20 else 300 if i>20 else 0
                check(hits==full and a==b==c==target,'Stepped reference failed')
    result={}
    for tag in sorted(categories-{'control'}):
        pits=[]
        for n in (512,1024):
            row=[blocks[tag,n,i] for i in range(-52,53)]
            uniform=[q for q in row if int(q['hit'])==n*n//8192 and q['low_mm']==q['high_mm']]
            def region(low,high):
                active=[int(q['median_mm']) for q in uniform if low<=abs(int(q['column']))<=high]
                return active[0] if len(active)==(2*(high-low+1)-(not low)) and len(set(active))==1 else None
            inside,road=region(0,8),region(32,40)
            if inside in (510,-500) or road in (510,-500):inside=road=None
            gap=inside-road if inside is not None and road is not None else None
            points=[abs(float(r['offset_m'])) for r in row if r['median_mm'] and gap and
                    (int(r['median_mm'])-road)/gap<.5]
            pits.append(dict(n=n,centre_mm=inside,inner_lane_mm=road,rise_mm=gap,
                first_below_half_m=min(points,default=None),flat_cells=len(uniform),cells=len(row)))
        result[tag]=pits
    return result


def projection(records):
    shots=[-315,-305,-295,-5,5,295,305]
    target=[7,7,6,6,4,4,0]
    check(7<=len(records)<=56 and len(records)%7==0,'Missing projection test')
    for v in range(len(records)//7):
        q=records[v*7:(v+1)*7]
        check([int(r['variant']) for r in q]==[v]*7 and [int(r['cut_mm']) for r in q]==shots
              and [int(r['expected']) for r in q]==target,'Reference cuts changed')
        measured=[int(r['mask']) for r in q]
        check(all(0<=k<=7 for k in measured) and (measured==target)==(v==len(records)//7-1),
              'Reference masks do not select the first calibrated projection')
    return len(records)//7-1


def direct_levels(samples,profile):
    by={(r['object'],int(r['column'])):r for r in samples}
    check(set(by)=={(o,i) for o in ('template','built') for i in range(-62,63)}
          and len(by)==len(samples),'Incomplete surface samples')
    results={}
    for label in ('template','built'):
        readable={int(by[label,i]['readable']) for i in range(-62,63)}
        check(readable in ({0},{1}),'Uncertain sample access')
        ok=readable=={1}
        level={}
        for i in range(-62,63):
            r=by[label,i]
            n=int(r['points'])
            check(0<=n<=5 and (ok or not n),'Unreadable road data')
            if not n:
                check(not r['lower_mm'] and not r['upper_mm'],'Missing height')
                continue
            a,b=float(r['lower_mm']),float(r['upper_mm'])
            check(-2000<=a<=b<=2000,'Surface range')
            if n==5 and b-a<.5:level[i]=(a+b)/2
        def around(columns):
            values=[level[k] for k in columns if k in level]
            return round(sum(values)/len(values),2) if len(values)==len(columns) and max(values)-min(values)<.5 else None
        centre=around(range(-8,9))
        road=around([j*sign for j in range(32,41) for sign in (-1,1)])
        delta=None if None in (centre,road) else round(centre-road,2)
        for row in profile.get(label,[]):
            for result,metric in [(centre,'centre_mm'),(road,'inner_lane_mm')]:
                if None not in (result,row[metric]):
                    check(abs(result-row[metric])<=5.1,'Optical and direct measurements disagree')
        results[label]=dict(readable=ok,centre_mm=centre,inner_lane_mm=road,rise_mm=delta)
    return results


def evaluate(root,ref):
    meta=table(root/'template.csv')
    check({int(r['segment']) for r in meta}==set(SITES[0]+SITES[3]),'Missing section')
    check(all(r['template']=='Medium Road' and
          sorted(abs(float(r[k])) for k in ('position6','position7'))==[4.5,4.5] for r in meta),'Different cross section')
    check(len({(r['surface'],r['slot6'],r['slot7']) for r in meta})==1,'Mixed offsets')
    details=table(root/'materials.csv')
    seen=table(root/'fixtures.csv')
    check(len(details)==len(seen) and all(lookup(d)==lookup(s) and d['frame']==s['frame']
          and d['shot']==s['shot'] for d,s in zip(details,seen)),'Misaligned material sample')
    positions=[lookup(s) for s in details if s['name']=='Manhole']
    expected=[lookup(s) for s in table(ref/'fixtures.csv') if s['name']=='Manhole']
    check(len(positions)>0 and sorted(expected)==sorted(positions),'Unmatched manholes')
    d=[r for r in details if r['name']=='Manhole']
    try:levels=elevation(table(root/'crossfalls.csv'))
    except ValueError as e:
        check(root.name=='grade01' and str(e)=='Stepped reference failed','Unrecognized failure')
        levels={}
    pick=None if root.name=='grade01' else projection(table(root/'alignment.csv'))
    check(bool(levels)==(pick is not None),'Invalid metrology state')
    direct={} if root.name=='grade01' else direct_levels(table(root/'samples-y.csv'),levels)
    return dict(sample_count=len(meta),position_count=len(set(positions)),manhole_observations=len(d),
        decal_flags=sum(int(r['decal']) for r in d),shaders=sorted({r['shader'] for r in d}),
        projection=pick,calibrated=bool(levels),profile=levels,**(dict(direct=direct) if direct else {}))


def verify(base):
    for p in sorted((base/'fixtures/grade').glob('*/result.json')):
        s=read(p)
        files={'fixtures.csv','materials.csv','template.csv','crossfalls.csv'}
        if p.parent.name!='grade01':files.update(['alignment.csv','samples-y.csv'])
        check(s['run']==p.parent.name and set(s['files'])==files,
              'Grade inputs')
        for key,item in s['files'].items():
            buf=(p.parent/key).read_bytes()
            check(sha256(buf).hexdigest()==item and
                  sha256(buf.replace(b'\n',b'\r\n')).hexdigest()==s['raw'][key],'Changed grade input')
        result=evaluate(p.parent,base/'fixtures/fixture01')
        check(result==s['test'],'Road survey changed')
        print('Median section ',s['run'],'calibrated' if result['calibrated'] else 'REJECTED',result['position_count'],'covers,',result['decal_flags'],'decal observations',
              {kind:[v['rise_mm'] for v in items] for kind,items in result['profile'].items()})


if __name__=='__main__':verify(Path(__file__).resolve().parents[1]/'evidence')
