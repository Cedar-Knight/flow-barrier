"""Development data only. Find where a parked divider fits the old body samples."""
import argparse
from pathlib import Path
import json
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit import EVID,RUNS,check,rows,write_csv,digest


def margins(folder):
    # Prior stationary positions only. Nothing predicts a future driver's path.
    src=RUNS/folder/'envelope.csv'
    proof=json.loads((EVID/'street'/folder/'rail.json').read_text())
    check(digest(src)==proof['files']['envelope.csv'],'Changed envelope')
    shift=proof['geometry']['shift_m']
    x=np.loadtxt(src,skiprows=1,delimiter=',',usecols=(0,1,2,4,6,7))
    rest=x[x[:,2]==0]
    check(shift in (5,6) and len(rest)>0 and max(abs(abs(rest[:,3])-rest[:,4]-.12-rest[:,5]))<.0005,
          'Wrong home coordinates')
    z=rest[:,3]+(6-shift)
    values=[]
    # Horizontal separation uses the same 0.12 m radius as the road controller.
    for cm in (0,20,25,28,30,32,33,34,35,36,37,40,50,100):
        delta=abs(z-cm/100)-rest[:,4]-.12
        n=int(np.argmin(delta))
        values.append([folder,shift,len(rest),cm,int(rest[n,0]),int(rest[n,1]),round(z[n],7),
                       round(rest[n,4],7),round(delta[n],7),int((delta<=0).sum())])
    return values


def build():
    root=EVID/'fixtures'
    result=[]
    for name in ('line04','line05','railF1','railF2'):
        v=margins(name)
        print(name,[(r[3],float(r[8]),r[-1]) for r in v if r[3] in (0,30,35,40)])
        result.extend(v)
    write_csv(root/'home.csv','run travel_m boxes offset_cm tick vehicle z dz gap_m contacts',result)


if __name__=='__main__':build()
