"""Reconcile native traffic-layer frames and camera geometry against audited A/A logs."""
import argparse
import csv
import json
from pathlib import Path
import sys
import numpy as np
import cv2
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit import RUNS,EVID,check,rows,write_csv,to_json,audit,digest

def data(folder):
    spec=json.loads((folder/'maps.json').read_text())
    check(spec['cadence']==8 and spec['window']==256,'Wrong reference clock')
    manifest=EVID/'view'
    if 'comparison' in spec:
        a,b=spec['names']
        check(a.isalnum() and b.isalnum() and a!=b,'Wrong pair')
        manifest=manifest/(b+'-'+a)
        from pair import compare_street
        _,expected=compare_street(a,b)
        check(spec['comparison']==expected,'Historical arm mismatch')
        check(list(map(int,(folder/'focus.txt').read_text().splitlines()[0].split()))==expected['segments'],
            'Wrong on-screen corridor')
        check('trial.txt' in spec['files'] and 'Scripted comparison anchor='+str(expected['middle'])+' ' in
            (folder/'survey.log').read_text(encoding='utf8'),'Missing intervention header')
    else:
        check(spec['names']==['quietB','quietC'] and not (folder/'trial.txt').exists(),'Wrong reference pair')
    check(spec==json.loads((manifest/'maps.json').read_text()),'Altered map identity')
    for file,sha in spec['files'].items():
        check(digest(folder/file)==sha==digest(manifest/file),'Replay input mismatch '+file)
    ids=[int(r['segment']) for r in rows(folder/'roads.csv')]
    check(len(set(ids))==len(ids) and len(ids)>0,'Duplicate link')
    timeline=list(rows(folder/'timeline.csv'))
    image=np.fromfile(folder/'overlay.bin',dtype='<i2').reshape(spec['shape'])
    check(image.shape==(2,len(timeline)//2,len(ids)) and (image>=-1).all() and (image<=1000).all(),'Map shape')
    links=[ids.index(int(k)) for k in (folder/'focus.txt').read_text().splitlines()[0].split()]
    records={}
    for n,r in enumerate(timeline):
        side,i=divmod(n,image.shape[1])
        t=256+128*i
        check(int(r['run'])==side and int(r['t'])==t,'Playback index')
        check(side==0 or r['frame']==timeline[i]['frame'],'Clock pairing')
        c=image[side,i]
        enough=int((c>=0).sum())
        check(enough==int(r['colored']) and enough+int(r['sparse'])+int(r['empty'])==len(ids),'Missing-data mask')
        records[side,t]=dict(frame=int(r['frame']),observed=enough,points=int(r['car_samples']),
            standing=int(r['stopped']),study=[int(c[j]) for j in links])
    return records,len(ids),[ids[j] for j in links]

def paired(a,b):
    check(a['source_frame']==b['source_frame'] and a['tick']==b['tick'] and a['zoom']==b['zoom'],'Mismatched visual pair')
    check(a['run']=='0' and b['run']=='1','Duplicate comparison')
    def delta(fields):
        return np.linalg.norm([float(a[k])-float(b[k]) for k in fields]).item()
    return delta('xyz'),delta(('fx','fy','fz'))

def review(folder,output,strict=True):
    lab=audit(folder)
    check(lab['mode']=='View','Expect a view capture')
    records,count,study=data(folder)
    spec=json.loads((folder/'maps.json').read_text())
    anchor=spec.get('comparison',{}).get('middle',6144)
    frames=list(rows(folder/'images.csv'))
    clip=(folder/'capture.txt').read_text().strip()=='Clip'
    span=96 if clip else 1
    check(len(frames)==span*4 and len({r['background_frame'] for r in frames})==1,'Replay length or moving background')
    log=(folder/'survey.log').read_text(encoding='utf8')
    check('Replay controls OK clicks=6' in log,'Buttons not exercised')
    rehearsal=(folder/'capture.txt').read_text().strip()=='Rehearsal'
    if rehearsal:check('play pause jump lock exit' in log and 'Transport OK stages=' in log,'Missing play and seek test')
    for n,r in enumerate(frames):
        side,t=int(r['run']),int(r['tick'])
        q=records[side,t]
        target=anchor-128*max(0,5-n%span//12) if clip else anchor
        check(t==target,'Unexpected timeline step')
        check(int(r['image'])==n and r['mode']=='TrafficRoutes' and int(r['drawn'])>0,'No overlay')
        check(side==n//span%2 and int(r['zoom'])==n//(span*2),'Shot sequence')
        check(int(r['observed'])==q['observed'] and q['frame']==int(r['source_frame']),'Wrong sample')
        check(r['unity']==r['overlay_frame'] and int(r['clicks'])>=6,'Outdated native layer')
        check((int(r['width']),int(r['height']))==(1600,900),'Replay size')
        if n:check(int(r['unity'])>int(frames[n-1]['unity']),'Render clock')
    if clip:check((folder/'view.rgb').stat().st_size==len(frames)*1600*900*3,'Missing RGB data')
    matches=[]
    for side in (0,2):
        for k in range(span):
            a,b=frames[side*span+k],frames[(side+1)*span+k]
            metres,aim=paired(a,b)
            stable=(not clip or 48<=k<80)
            outside=max(int(a['outside']),int(b['outside']))
            if stable and strict:
                check(metres<=.03 and aim<=.0002,'Camera not settled')
                check(outside==0,'Road endpoints outside presentation area')
            matches.append([side//2,k,a['tick'],int(stable),round(metres,6),round(aim,8),outside])
    stills=[]
    for i in range(4):
        ix=i*span+(72 if clip else 0)
        file=folder/('view-'+str(ix)+'.png')
        pixels=cv2.imread(str(file))
        check(pixels is not None and pixels.shape==(900,1600,3) and pixels.std()>12,'Blank still')
        r=frames[ix]
        # GenericTabFocused in the game's default atlas is cyan. Only test
        # the active/inactive tab ordering, not a fixed target colour.
        brightness=[float(pixels[147:171,a:b,0].mean()) for a,b in ((40,163),(173,292))]
        check(brightness[i%2]>brightness[1-i%2]+30,'Wrong selected tab')
        stills.append(dict(name=file.name,sha=digest(file),side=i%2,zoom=i//2,
            tick=int(r['tick']),**records[i%2,int(r['tick'])]))
    stable=[x for x in matches if x[3]]
    result=dict(run=folder.name,scenario='Fix the Traffic',group='A/B' if 'comparison' in spec else 'A/A',
        sources=spec['names'],anchor=anchor,study=study,links=count,
        renders=len(frames),initial_clicks=6,clicks=int(frames[-1]['clicks']),paired_intervals=len(records)//2,
        rehearsed_transport=rehearsal,
        matched_checks=len(stable),max_position_m=max(x[4] for x in stable),max_aim_delta=max(x[5] for x in stable),
        max_outside=max(x[6] for x in stable),stills=stills)
    write_csv(output/'pairs.csv','zoom i tick stable delta_m forward_delta outside',matches)
    write_csv(output/'images.csv',list(frames[0]),(r.values() for r in frames))
    to_json(output/'view.json',result)
    to_json(output/'audit.json',lab)
    print({k:v for k,v in result.items() if k!='stills'})
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('name')
    parser.add_argument('--pilot',action='store_true')
    opt=parser.parse_args()
    check(opt.name.isalnum(),'Run label')
    review(RUNS/opt.name,EVID/'view'/opt.name,not opt.pilot)
