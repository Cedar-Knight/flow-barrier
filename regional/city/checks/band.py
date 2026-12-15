"""Measure lower projected extent in game metres, including raster tolerance."""
import csv
import math
from pathlib import Path


def check(ok,message):
    if not ok:raise ValueError(message)


def gauge(data):
    records={(int(r['resolution']),int(r['ray'])):r for r in data}
    check(len(records)==len(data)==50,'Band coverage')
    results=[]
    for n in (512,1024):
        check({ray for nn,ray in records if nn==n}==set(range(-1,24)),'Band angle coverage')
        a=records[n,-1]
        x0,x1,rows,pixels=[int(a[k]) for k in ('x0','x1','rows','pixels')]
        # 400 x 500 mm target, plus two out-of-height witnesses.
        check(abs(x0-.4*n)<=1 and abs(x1+1-.6*n)<=1 and abs(rows-.25*n)<=1 and
              pixels==rows*(x1-x0+1) and float(a['scale'])==1,'Reference rectangle or height clipping failed')
        maximum=0;ray=-1
        for i in range(24):
            b=records[n,i]
            x0,x1,rows,pixels=[int(b[k]) for k in ('x0','x1','rows','pixels')]
            check(0<x0<x1<n-1 and rows>n/2 and rows<=n and rows<=pixels<=rows*(x1-x0+1)
                  and float(b['scale'])==1,'No stable fixture silhouette')
            reach=max(n//2-x0,x1+1-n//2)*2/n
            if reach>maximum:maximum,ray=reach,i
        bound=(maximum+4/n)/math.cos(math.pi/48)
        results.append(dict(size=n,projection=round(maximum,8),maximum_at=ray,
                            padded_m=round(bound,8)))
    check(abs(results[0]['projection']-results[1]['projection'])<=.01,'Resolution sensitivity')
    # Reserve two pixels at each resolution and half an angular step.
    # Subpixel structures can still be missed by this geometric screen.
    return dict(rays=24,low_m=-.5,high_m=1.5,views=results,
                radius_m=math.ceil(max(r['padded_m'] for r in results)*1000)/1000)


def measure(p):
    with (p/'light-base.csv').open(newline='',encoding='utf-8-sig') as f:return gauge(list(csv.DictReader(f)))


if __name__=='__main__':
    import sys
    print(measure(Path(sys.argv[1])))
