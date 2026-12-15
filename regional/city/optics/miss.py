"""Export one unaltered mismatch from a completed depth audit."""
import argparse
from pathlib import Path
import json
import hashlib
import cv2
from examples import validate
from metrics import check,EVID,RUNS,digest,rows,to_json

def copy_example(run):
    check(run.isalnum(),'Run id')
    base=EVID/'depth'/run
    info=json.loads((base/'summary.json').read_text())
    source=RUNS/run
    failures=[r for r in rows(base/'frames.csv') if int(r['stock_delta'])!=0]
    if not failures:
        print('No count discrepancy in',run)
        return
    row=min(failures,key=lambda v:(-int(v['ground']),int(v['site']),int(v['index'])))
    site=int(row['site'])
    camera,=[c for c in info['cameras'] if c['site']==site]
    file=source/('truth-'+str(site))/'rgb.raw'
    check(digest(file)==camera['rgb'],'RGB archive has changed')
    frame_bytes=640*360*3
    at=int(row['frame'])
    check(0<=at<camera['frames'] and int(row['index'])==1+6*at,'Depth index')
    record,=[r for r in rows(source/'exposures.csv') if r['site']==row['site'] and r['index']==row['index']]
    check(record['t']==row['tick'],'Wrong clock')
    with file.open('rb') as f:
        f.seek(frame_bytes*at)
        data=f.read(frame_bytes)
    rgb=validate(data,record)
    path=base/'mismatch.png'
    check(cv2.imwrite(str(path),rgb[:,:,::-1]),'Could not export')
    check(cv2.imread(str(path))[::-1,:,::-1].tobytes()==data,'Image bytes differ')
    to_json(base/'mismatch.json',dict(sample=row,frame_sha256=hashlib.sha256(data).hexdigest(),
                                  source=camera['rgb'],png=digest(path)))
    print(run,row['site'],row['index'],row['ground'],row['observations'],row['parked_targets'])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run')
    copy_example(p.parse_args().run)
