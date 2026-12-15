"""Export one unaltered decoded image of an independently checked moving divider."""
import argparse
import json
import cv2
from review import RUNS,EVID,rows,digest,to_json,check

def export(name,returning):
    check(name.isalnum(),'Invalid run')
    folder=RUNS/name
    out=EVID/'film'/name
    meta=json.loads((out/'film.json').read_text())
    raw=folder/'street.mp4'
    check(meta['name']==name and not meta['partial'] and 'rail' in meta and
          digest(raw)==meta['digest'] and digest(folder/'live.csv')==meta['frame_ledger']
          and digest(folder/'rail.csv')==meta['rail']['ledger'],'Source film changed')
    ticks=list(rows(folder/'live.csv'))
    candidates=[v for v in rows(out/'visibility.csv') if int(v['returning'])==returning and int(v['matched'])>=3]
    check(candidates,'No optically confirmed moving frame')
    chosen=min(candidates,key=lambda r:(abs(float(r['pose'])-208),-int(r['matched']),int(r['frame'])))
    index=int(chosen['frame'])
    item=ticks[index]
    check(item['stroke']=='MOVE' and item['time']==chosen['tick'] and item['pose']==chosen['pose'],'Mismatched exposure')
    path=out/f'move-{index}.png'
    capture=cv2.VideoCapture(str(raw))
    try:
        check(capture.isOpened() and capture.set(cv2.CAP_PROP_POS_FRAMES,index),'Seek failed')
        ok,image=capture.read()
        check(ok and image.shape==(900,1600,3) and int(capture.get(cv2.CAP_PROP_POS_FRAMES))==index+1
              and abs(capture.get(cv2.CAP_PROP_POS_MSEC)-index*1000/meta['fps'])<.2,'Unexpected frame')
        check(cv2.imwrite(str(path),image),'Image export')
    finally:
        capture.release()
    result=dict(source=meta['digest'],name=name,selected=chosen,sha256=digest(path),
                rule='Closest observed pose to 208 out of 416 with at least three visible reflector pairs.')
    to_json(out/f'move-{index}.json',result)
    print(path)
    print(chosen)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('name')
    parser.add_argument('--returning',action='store_true')
    options=parser.parse_args()
    export(options.name,int(options.returning))
