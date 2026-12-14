"""Make replay input for a sealed native test without positions or messages."""
import argparse
import csv
from pathlib import Path
import os
import sys
from verify import WORK,rows,check
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
from frames import Feed,FIELDS
from optics import BYTES


def export(root,dst):
    data={}
    for row in rows(root/'optical.csv'):
        key=int(row['round']),int(row['site'])
        data.setdefault(key,[]).append([row['frame'],row['t'],9,24,45,row['offset']])
    for (i,j),samples in data.items():
        name='r%02ds%d'%(i,j)
        p=dst/name;src=root/f'camera-{i}-{j}.raw'
        check(src.stat().st_size==len(samples)*BYTES,'Length')
        p.mkdir(parents=True,exist_ok=False)
        with (p/'mount.csv').open('w',encoding='ascii',newline='') as f:
            writer=csv.writer(f,lineterminator='\n')
            writer.writerow(FIELDS)
            writer.writerows(samples)
        os.link(src,p/'rgb.raw')
        check(len(Feed(p))==len(samples),'Re-export clock')
        print(name,len(samples),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('session',type=Path)
    cli.add_argument('--to',type=Path)
    a=cli.parse_args()
    export(a.session,a.to or WORK/'readbacks'/a.session.name/'camera')
