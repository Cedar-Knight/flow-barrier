"""Verify the retained raw sensor samples against the in-process RGB statistics."""
from argparse import ArgumentParser
import cv2
import numpy as np
from texture import scene_ok
from metrics import RUNS,EVID,rows,check,digest,save

def validate(raw,entry):
    check(len(raw)==640*360*3 and entry['accepted']=='1','Unsubmitted or incomplete readback')
    flat=np.frombuffer(raw,np.uint8)
    witness=flat[::113]
    check(abs(float(witness.mean())-float(entry['mean']))<=.0051 and
          abs(float(witness.std())-float(entry['sd']))<=.0051,'Statistics do not match the exposure')
    return flat.reshape(360,640,3)[::-1]

def run(name,write=False,review=None,*,out=None):
    check(name.isalnum(),'Bad identifier')
    folder=RUNS/name
    poses=list(rows(folder/'poses.csv'))
    depth=review is not None
    if depth:check((folder/'depth.txt').read_text().strip()=='sample-1-of-6','Missing depth marker')
    destination=out if out is not None else (review if depth else EVID/'eyes'/name)
    destination.mkdir(exist_ok=True,parents=True)
    records=[]
    expected=set()
    saved=set(folder.glob('site-*.rgb'))
    for entry in rows(folder/'exposures.csv'):
        block,site,index=[int(entry[k]) for k in ('block','site','index')]
        if not(entry['accepted']=='1' and index in (1,19)):continue
        path=folder/f'site-{block}-{site}-{index}.rgb'
        check(path not in expected and path in saved,'Missing or repeated image')
        expected.add(path)
        raw=path.read_bytes()
        rgb=validate(raw,entry)
        pose=poses[site]
        item=dict(run=name,block=block,slot=site,segment=pose['segment'],frame=index,time=entry['t'],unity=entry['unity'],
                  mean=entry['mean'],sd=entry['sd'],scene_detail=int(scene_ok(rgb)),source=digest(path),png='')
        if write and index==19:
            check((depth or name in ('rank01','rank02r')) and block==1 and site<5,'Limit lossless exports to the corridor')
            image=destination/f'lens-{site}.png'
            check(cv2.imwrite(str(image),rgb[:,:,::-1]),'Write failed')
            check(cv2.imread(str(image))[::-1,:,::-1].tobytes()==raw,'RGB round trip')
            item['png']=digest(image)
        records.append(item)
    check(expected==saved and len(records)>0,'Missing sample records')
    save(destination,'examples.csv',records)
    print(name,len(records),'samples,',sum(r['scene_detail'] for r in records),'with visible texture,',
          sum(bool(r['png']) for r in records),'lossless exports')
    return records

if __name__=='__main__':
    cli=ArgumentParser()
    cli.add_argument('names',nargs='+')
    cli.add_argument('--corridor',action='store_true')
    args=cli.parse_args()
    for n in args.names:run(n,args.corridor)
