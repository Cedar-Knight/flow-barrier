"""Retain the first complete full-period recording that failed the UI check."""
from pathlib import Path
import json
import numpy as np
import cv2
from encode import H,W,RUNS,EVID,check,digest,to_json,select_frame
from whole_check import split_capture

def assess(name):
    check(name=='wide01','Unexpected rejection')
    folder=RUNS/name
    dest=EVID/'view'/name
    summary=json.loads((dest/'view.json').read_text())
    source=folder/'view.rgb'
    data=np.memmap(source,dtype='u1',mode='r',shape=(576,H,W,3))
    check(len(data)==summary['renders'] and summary['anchor']==32768,'Wrong source')
    bad=[]
    for i,raw in enumerate(data):
        tab=i//96%3
        frame=raw[::-1,:,::-1]
        select_frame(frame,tab)
        if tab!=2:continue
        try:split_capture(frame,summary['totals'])
        except ValueError as error:
            if str(error)!='Incorrect category colour or width':raise
            bad.append(i)
    check(bad==[548],'Different bar mismatch')
    path=dest/'blocked.png'
    image=data[bad[0],::-1,:,::-1]
    check(cv2.imwrite(str(path),image) and np.array_equal(cv2.imread(str(path)),image),'Lost witness')
    to_json(dest/'rejected.json',dict(run=name,frames=len(data),rejected=bad,raw=digest(source),
            image=digest(path),accepted=False,
            review='A library tutorial and its highlight overlap the bottom bar. No video published.'))
    print('Rejected',name,bad)

if __name__=='__main__':assess('wide01')
