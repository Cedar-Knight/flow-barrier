"""Verify clock, road data and native traffic cameras for A/A and A/B playback."""
import argparse
import csv
import json
from pathlib import Path
import sys
import numpy as np
import cv2
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit import RUNS,EVID,check,rows,write_csv,to_json,audit,digest

def changes(image,raw):
    a,b=image
    shared=(a>=0)&(b>=0)
    expected=np.where(shared,b-a,-32768)
    check(raw.shape==expected.shape and np.array_equal(raw,expected),'Incorrect paired difference map')
    check(np.all(raw[shared]>=-1000) and np.all(raw[shared]<=1000),'Map change range')
    return shared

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
    if 'comparison' in spec:
        delta=np.fromfile(folder/'changes.bin',dtype='<i2').reshape(image.shape[1:])
        shared=changes(image,delta)
        for i,row in enumerate(delta):
            t=256+128*i
            a,b=records[0,t],records[1,t]
            records[2,t]=dict(frame=a['frame'],observed=int(shared[i].sum()),
                city_pp=round(100*(b['standing']/b['points']-a['standing']/a['points']),5),
                fewer=int(np.count_nonzero((row<0)&shared[i])),more=int(np.count_nonzero(row>0)),
                same=int(np.count_nonzero(row==0)),
                study=[int(row[j]) if shared[i,j] else None for j in links])
    else:check(not (folder/'changes.bin').exists(),'Unexpected difference map')
    return records,len(ids),[ids[j] for j in links]

def paired(a,b,other=1):
    check(a['source_frame']==b['source_frame'] and a['tick']==b['tick'] and a['zoom']==b['zoom'],'Mismatched visual pair')
    check(a['run']=='0' and b['run']==str(other),'Duplicate comparison')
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
    arms=3 if 'comparison' in spec else 2
    check(len(frames)==span*2*arms and len({r['background_frame'] for r in frames})==1,'Replay length or moving background')
    log=(folder/'survey.log').read_text(encoding='utf8')
    check('Replay controls OK clicks=6' in log,'Buttons not exercised')
    rehearsal=(folder/'capture.txt').read_text().strip()=='Rehearsal'
    navigation=rehearsal or (clip and (folder/'overview.json').exists())
    if navigation:check('play pause jump lock exit' in log and 'Transport OK stages=' in log,'Missing play and seek test')
    if navigation and arms==3:check('Change map OK lock seek focus' in log,'Missing change layer test')
    shown=records
    whole=(folder/'overview.json').exists()
    if whole:
        path=EVID/'view'/'-'.join(reversed(spec['names']))
        check(navigation and arms==3 and 'Overview controls OK clock lock start modes' in log,'Whole-run controls')
        if __package__:from .whole_check import inspect
        else:from whole_check import inspect
        shown,anchor=inspect(folder,path,records)
        check('Overview checked links='+str(count)+' common='+str(shown[2,anchor]['observed']) in log,'Whole-run readback')
    for n,r in enumerate(frames):
        side,t=int(r['run']),int(r['tick'])
        q=shown[side,t]
        target=anchor-128*max(0,5-n%span//12) if clip and not whole else anchor
        check(t==target,'Unexpected timeline step')
        check(int(r['image'])==n and r['mode']=='TrafficRoutes' and int(r['drawn'])>0,'No overlay')
        check(side==n//span%arms and int(r['zoom'])==n//(span*arms),'Shot sequence')
        check(int(r['observed'])==q['observed'] and q['frame']==int(r['source_frame']),'Wrong sample')
        check(r['unity']==r['overlay_frame'] and int(r['clicks'])>=6,'Outdated native layer')
        check((int(r['width']),int(r['height']))==(1600,900),'Replay size')
        if n:check(int(r['unity'])>int(frames[n-1]['unity']),'Render clock')
    if clip:check((folder/'view.rgb').stat().st_size==len(frames)*1600*900*3,'Missing RGB data')
    matches=[]
    for side in (0,arms):
        for k in range(span):
            subset=[frames[(side+j)*span+k] for j in range(arms)]
            a=subset[0]
            deltas=[paired(a,b,j) for j,b in enumerate(subset[1:],1)]
            metres,aim=map(max,zip(*deltas))
            stable=(not clip or 48<=k<80)
            outside=max(int(v['outside']) for v in subset)
            if stable and strict:
                check(metres<=.03 and aim<=.0002,'Camera not settled')
                check(outside==0,'Road endpoints outside presentation area')
            matches.append([side//arms,k,a['tick'],int(stable),round(metres,6),round(aim,8),outside])
    stills=[]
    for i in range(arms*2):
        ix=i*span+(72 if clip else 0)
        file=folder/('view-'+str(ix)+'.png')
        pixels=cv2.imread(str(file))
        check(pixels is not None and pixels.shape==(900,1600,3) and pixels.std()>12,'Blank still')
        r=frames[ix]
        # GenericTabFocused in the game's default atlas is cyan. Only test
        # the active/inactive tab ordering, not a fixed target colour.
        tabs=((40,163),(173,292)) if arms==2 else ((42,115),(128,212),(223,291))
        brightness=[float(pixels[147:171,a:b,0].mean()) for a,b in tabs]
        check(all(brightness[i%arms]>value+30 for j,value in enumerate(brightness) if j!=i%arms),'Wrong selected tab')
        stills.append(dict(name=file.name,sha=digest(file),side=i%arms,zoom=i//arms,
            tick=int(r['tick']),**shown[i%arms,int(r['tick'])]))
    stable=[x for x in matches if x[3]]
    result=dict(run=folder.name,scenario='Fix the Traffic',group='A/B' if 'comparison' in spec else 'A/A',
        sources=spec['names'],anchor=anchor,study=study,links=count,
        renders=len(frames),initial_clicks=6,clicks=int(frames[-1]['clicks']),paired_intervals=len(records)//arms,
        rehearsed_transport=navigation,
        matched_checks=len(stable),max_position_m=max(x[4] for x in stable),max_aim_delta=max(x[5] for x in stable),
        max_outside=max(x[6] for x in stable),stills=stills)
    if arms==3:
        if whole:
            result.update(overview=digest(folder/'overview.json'),whole_map=digest(folder/'whole.bin'),
                totals=shown[2,anchor])
        result.update(changes_sha256=digest(folder/'changes.bin'),change_cells=count*result['paired_intervals'],
            unit='Study road values are in tenths of a percent or tenths of a percentage point on the change layer.')
        fields='tick observed fewer same more city_pp'
        write_csv(output/'changes.csv',fields,([t]+[row[k] for k in fields.split()[1:]]
            for (side,t),row in records.items() if side==2))
    write_csv(output/'pairs.csv','zoom i tick stable delta_m forward_delta outside',matches)
    write_csv(output/'images.csv',list(frames[0]),(r.values() for r in frames))
    if (folder/'breakdown.txt').is_file():
        check(whole and navigation,'Unexpected breakdown player')
        if __package__:from .whole_check import split_capture
        else:from whole_check import split_capture
        z=result['totals']
        logrow='Overview split %d %d %d excluded %d'%(z['fewer'],z['same'],z['more'],count-z['observed'])
        check(logrow in log and 'Overview loan shortcut '+str(spec['comparison']['middle']) in log,
              'Breakdown or study shortcut not exercised')
        still_ids=[i*span+(72 if clip else 0) for i in range(6)]
        result['breakdown']=[split_capture(cv2.imread(str(folder/f'view-{still_ids[i]}.png')),z) for i in (2,5)]
        if __package__:from .direction_check import inspect as check_direction
        else:from direction_check import inspect as check_direction
        result['directions']=check_direction(folder,output,EVID,spec['names'],log,still_ids)
    if (folder/'intervention.txt').is_file():
        source=EVID/'street'/spec['names'][1]
        expected=['ASK','WITHDRAW','OPEN','ASK_RETURN','RETURN_WITHDRAW','RESTORED']
        steps=[r for r in rows(source/'actions.csv') if r['action'] in expected]
        ticks=[int(r['tick']) for r in steps]
        clock=' '.join(map(str,ticks))
        verify=json.loads((source/'verification.json').read_text())['search_gate']
        check(whole and verify['verified'] and (folder/'intervention.txt').read_text().strip()==clock and
              [r['action'] for r in steps]==expected and 'Transport OK stages=9 ' in log and
              ticks[3:5]==[verify['requested'],verify['until']] and 'Admission clock '+clock in log,'Action marks')
        result.update(intervention=ticks,action_source=digest(source/'actions.csv'))
    if (folder/'scene.txt').is_file():
        check(whole and rehearsal,'Unexpected scene test')
        from scene_review import inspect as check_scene
        result['scene']=check_scene(folder,output,log,frames)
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
