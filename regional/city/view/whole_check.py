"""Independent check of the paired, non-overlapping horizon layer."""
import json
from pathlib import Path
import numpy as np
from audit import check,rows,digest

def split_capture(image,totals):
    # Fixed native player capture is 1600 by 900 and uses a 1920 by 1080 canvas.
    # Validate the category layout directly from interior pixel samples.
    check(image.shape==(900,1600,3),'Breakdown resolution')
    counts=[int(totals[k]) for k in ('fewer','same','more')]
    common=sum(counts)
    check(common==totals['observed'] and common>0,'Breakdown counts')
    edges=np.rint((401+np.rint(1040.*np.cumsum([0,*counts])/common))*5/6).astype(int)
    line=image[852:860].astype(float)
    colors=np.array([[114,195,151],[234,223,207],[86,94,216]])
    details=[]
    for a,b,c in zip(edges,edges[1:],colors):
        check(b-a>12,'Category too narrow for this trial')
        error=np.max(abs(line[:,a+3:b-3]-c),axis=2)
        good=float(np.mean(error<15))
        check(good>.98,'Incorrect category colour or width')
        details.append(round(good,5))
    return dict(counts=counts,edges=edges.tolist(),match=details)

def inspect(folder,home,frames):
    summary=json.loads((folder/'overview.json').read_text())
    check(digest(folder/'overview.json')==digest(home/'overview.json'),'Overview specification')
    for k,h in summary['files'].items():
        check(digest(folder/k)==h==digest(home/k),'Whole-run input drift '+k)
    people=list(rows(folder/'total.csv'))
    data=list(rows(folder/'link_counts.csv'))
    ids=[r['segment'] for r in rows(folder/'roads.csv')]
    focus=(folder/'focus.txt').read_text().splitlines()[0].split()
    masks=[];values=[];out={}
    n=len(ids)
    check(len(data)==n*2 and len(people)==2,'Horizon inputs')
    for side,q in enumerate(people):
        tick=int(q['ticks']);steps=[r for (a,t),r in frames.items() if a==side and t%256==0]
        check(int(q['arm'])==side and tick==len(steps)*256==32768,'Census coverage')
        check(int(q['frame'])==steps[-1]['frame'] and
              sum(r['standing'] for r in steps)==int(q['stopped']) and
              sum(r['points'] for r in steps)==int(q['samples']),'Repeated or missing windows')
        links=data[n*side:n*(side+1)]
        check([r['segment'] for r in links]==ids and all(int(r['arm'])==side for r in links),'Whole-run links')
        row=[]
        for x in links:
            total,stop,life,blocks=[int(x[k]) for k in ('samples','stopped','identities','blocks')]
            check(0<=stop<=total and 0<=life<=total and 0<=blocks<=min(128,total),'Bad whole-run counts')
            v=round(1000*stop/total) if total>=128 and life>=4 and blocks>=4 else -1
            check(v==int(x['color']),'Whole-run link arithmetic')
            row.append(v)
        for key,what in (('located','samples'),('map_stopped','stopped')):
            check(int(q[key])==sum(int(r[what]) for r in links),'Whole-run map conservation')
        values.append(np.array(row))
        masks.append(values[-1]>=0)
        check(int(q['eligible'])==int(masks[-1].sum()),'Whole-run coverage')
        out[side,tick]=dict(frame=int(q['frame']),points=int(q['samples']),standing=int(q['stopped']),
            observed=int(q['eligible']),study=[row[ids.index(k)] for k in focus])
    a,b=people;both=masks[0]&masks[1]
    delta=np.where(both,values[1]-values[0],-32768)
    check(np.array_equal(np.fromfile(folder/'whole.bin',dtype='<i2'),delta),'Signed full-horizon map mismatch')
    counts=[int(both.sum()),int(((delta<0)&both).sum()),int((delta==0).sum()),int((delta>0).sum())]
    check(counts==[summary[k] for k in ('valid','fewer','same','more')],'Whole-run categories')
    def diff(stopped,total):
        return round(100*(int(b[stopped])/int(b[total])-int(a[stopped])/int(a[total])),5)
    out[2,tick]=dict(frame=int(a['frame']),observed=counts[0],fewer=counts[1],same=counts[2],more=counts[3],
        city_pp=diff('stopped','samples'),road_pp=diff('road_stopped','road'),
        study=[int(delta[ids.index(k)]) if both[ids.index(k)] else None for k in focus])
    return out,tick
