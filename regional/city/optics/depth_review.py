"""Independent accuracy check on archived RGB proposals and extra camera passes."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile
import numpy as np
from metrics import EVID,RUNS,check,rows,save,to_json,digest,analyse
from examples import validate,run as original_frames
from depth_match import match,aggregate

def estimates(folder,stage,instant=None):
    settings=json.loads((folder/'worker.json').read_text())
    for src,expected in settings.items():
        check(Path(src).name==src and digest(stage/src)==expected,'Sensor implementation changed '+src)
    sys.path.insert(0,str(stage))
    import worker
    from frames import Packet
    from optics import Camera
    from variants import HEADER,COLUMNS
    check(Path(worker.__file__).resolve()==(stage/'worker.py').resolve(),'Wrong sensor build')
    class Tap(worker.QueueMonitor):
        def sample(self,frame,dets):
            answer=super().sample(frame,dets)
            self.saved=answer.objects
            return answer
    lens=list(map(float,(folder/'lens.txt').read_text().splitlines()))
    cfg=worker.Settings(lens[1],lens[2],outer=9.)
    observed={}
    instances={};seq={};residual=0.
    with (folder/'features.bin').open('rb') as f:
        for row in rows(folder/'optical.csv'):
            block,site,index,at,n=HEADER.unpack(f.read(HEADER.size))
            check(block==1 and 0<=site<5 and 0<=n<=4096 and
                (block,site,index)==tuple(int(row[k]) for k in ('round','site','frame')) and
                abs(float(row['t'])-at)<1e-7,'Unmatched measurement')
            features=np.frombuffer(f.read(n*40),'<f4').reshape(n,10)
            if index==0:
                check(site not in instances,'Multiple starts')
                instances[site]=worker.Station(cfg)
                instances[site].track=Tap(cfg)
                seq[site]=0
            check(index==seq[site],'Proposal order')
            seq[site]+=1
            packet=Packet(index,at,Camera(9.,24.,45.,float(row['offset']))).validate()
            state=instances[site].read(packet,features,float(row['model_ms'])>=0)
            residual=max(residual,max(abs(float(row[k])-v) for k,v in zip(COLUMNS,state,strict=True)))
            if index%6!=1:continue
            outputs=[]
            for obj in instances[site].track.saved:
                check(0<=obj.index<n,'Track overrun')
                outputs.append(dict(box=features[obj.index,:4].tolist(),stopped=bool(obj.stopped),
                                    sign=int(obj.sign),weak=obj.key<0))
            observed[site,index]=dict(t=at,objects=outputs,proposals=n)
            if instant is not None:
                observed[site,index]['inventory']=instant(instances[site].track,packet,features,float(row['model_ms'])>=0)
        check(not f.read(1),'Unmatched feature packets')
    check(residual<.01 and len(instances)==5,'Optical replay mismatch')
    return observed,round(float(residual),7)

def brightness(raw,mask,items):
    result={}
    for a in items:
        if not int(a['keep']):continue
        slot=int(a['slot'])
        pixels=raw[mask==slot]
        check(len(pixels)==int(a['pixels']) and len(pixels)>0,'Unmatched label pixels')
        luma=pixels[:,0]*.2126+pixels[:,1]*.7152+pixels[:,2]*.0722
        result[slot]=round(float(np.median(luma)),5)
    return result

def analyse_view(name,root,oracle,out,site,expected,received):
    import labels
    dest=out/oracle.name
    check(oracle.name=='truth-'+str(site),'Unexpected site')
    report=labels.annotate(oracle,dest)
    ledger=list(rows(oracle/'join.csv'))
    clocks=list(rows(oracle/'frames.csv'))
    n=len(ledger)
    check(n==len(clocks)==report['proof_frames']==report['frames'] and n>2 and report['examined']>0,
          'Missing independent renders')
    images=labels.raw(oracle,'rgb',n)
    layer=labels.raw(oracle,'checks',n)
    material=labels.raw(oracle,'id',n)
    actors=defaultdict(list)
    with gzip.open(dest/'bodies.csv.gz','rt',encoding='utf-8',newline='') as f:
        for x in csv.DictReader(f):actors[int(x['frame'])].append(x)
    frames=[];truth=[];outputs=[];origins=set()
    for j,(event,clock) in enumerate(zip(ledger,clocks,strict=True)):
        index=1+6*j
        check(j==int(event['frame'])==int(clock['frame'])==int(clock['proof']) and
              int(event['site'])==site and int(event['index'])==index and event['block']=='1','Wrong sample clock')
        exposure=expected.pop((site,index))
        observed=received.pop((site,index))
        check(event['unity']==clock['unity']==exposure['unity'] and
              event['t']==exposure['t'] and abs(float(event['t'])-observed['t'])<1e-6,'RGB clock drift')
        epoch=float(clock['reference'])+float(clock['timer'])-float(event['t'])
        check(abs(epoch-round(epoch))<.0001,'Bad label time')
        origins.add(round(epoch))
        raw=images[j].tobytes()
        validate(raw,exposure)
        if index in (1,19):check(raw==(root/f'site-1-{site}-{index}.rgb').read_bytes(),'Sensor frame changed')
        mask=labels.identifiers(material[j],len(actors[j]))
        luma=brightness(layer[j],mask,actors[j])
        people,est=match(actors[j],observed['objects'],luma)
        key=dict(run=name,site=site,frame=j,index=index,tick=event['t'])
        positives=sum(r['found'] for r in people)
        frames.append(dict(**key,proposals=observed['proposals'],ground=len(people),usable=sum(r['keep'] for r in people),
                           observations=len(est),matches=positives,parked_targets=sum(int(r['role'])==2 and int(r['keep']) for r in actors[j]),
                           parked_matches=sum(r['reason']=='parked' for r in est),stock_delta=len(est)-len(people)))
        truth.extend(dict(**key,**r) for r in people)
        outputs.extend(dict(**key,**r) for r in est)
    check(len(origins)==1,'Reference clock discontinuity')
    shutil.copyfile(oracle/'join.csv',dest/'join.csv')
    summary=dict(site=site,frames=n,origin=origins.pop(),reprojection=report['max_pixel_error'],support=report['support'],
                 changed=report['supported'],foreground=report['examined'],join=digest(dest/'join.csv'),
                 labels=digest(dest/'bodies.csv.gz'),rgb=report['sha_rgb'],source=report['source'])
    return summary,frames,truth,outputs

def process(name,stage):
    check(name.isalnum(),'Run name')
    folder=RUNS/name
    check((folder/'depth.txt').read_text().strip()=='sample-1-of-6','Not a depth probe')
    # Seal the image estimates before loading any game-derived labels.
    observations,error=estimates(folder,stage)
    expected={}
    for r in rows(folder/'exposures.csv'):
        if r['accepted']=='1' and int(r['index'])%6==1:
            key=int(r['site']),int(r['index'])
            check(key not in expected,'Duplicate exposure')
            expected[key]=r
    check(observations.keys()==expected.keys(),'Proposal index differs from sensor')
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'vision'))
    blocks,sites,meta=analyse(folder)
    check(len(blocks)==1 and len(sites)==5 and blocks[0]['locations']==5 and
          blocks[0]['readback']=='direct' and meta['end']==4096,'Unexpected capture')
    target=EVID/'depth'/name
    target.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=RUNS.parent,prefix='depth-review-') as private:
        work=Path(private)
        cameras=[];truth=[];outputs=[];frames=[]
        for site in range(5):
            item,ticks,vehicles,results=analyse_view(name,folder,folder/f'truth-{site}',work,site,expected,observations)
            cameras.append(item)
            frames.extend(ticks);truth.extend(vehicles);outputs.extend(results)
            print('site',site,'frames',len(ticks),'road',len(vehicles),'occupancy',len(results),'support',item['support'],flush=True)
        check(not expected and not observations and len({v['origin'] for v in cameras})==1,'Missing label sample')
        check(truth and outputs,'No occupancy test')
        groups,notes=aggregate(truth,outputs,frames)
        for leaf,data in [('frames.csv',frames),('road.csv',truth),('occupancy.csv',outputs),
                          ('coverage.csv',groups),('attribution.csv',notes)]:save(work,leaf,data)
        original_frames(name,True,work)
        support=sum(v['changed'] for v in cameras)/sum(v['foreground'] for v in cameras)
        proof=dict(run=name,live_replay_max_error=error,frames=len(frames),road=len(truth),observations=len(outputs),
                   exact_count=sum(r['stock_delta']==0 for r in frames),
                   stock_mae=round(sum(abs(r['stock_delta']) for r in frames)/len(frames),6),
                   parked_targets=sum(r['parked_targets'] for r in frames),
                   changed_under_mask=round(support,6),cameras=cameras,
                   features=digest(folder/'features.bin'),worker=digest(folder/'worker.json'),
                   files={p.name:digest(p) for p in work.glob('*.csv')})
        to_json(work/'summary.json',proof)
        shutil.copytree(work,target,dirs_exist_ok=True)
        print(groups,notes)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('name')
    parser.add_argument('--stage',type=Path,default=RUNS.parent/'optics/camera')
    args=parser.parse_args()
    process(args.name,args.stage)
