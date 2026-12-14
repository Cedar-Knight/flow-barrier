"""Fit on declared training cities only. Select with the tuning city only."""
import argparse
import copy
import json
import math
from pathlib import Path
import time
import numpy as np
import torch
import cv2
from boxes import Measures
from model import Lens
from learning import Archive,Augment,loss,normalize
from prepare import WORK,WIDTH,HEIGHT
from plan import BASE
from detect import decode,U,V
from records import to_json,check,digest


@torch.inference_mode()
def validate(model,dev,device,batch):
    model.eval()
    stats=Measures()
    for start in range(0,len(dev),batch):
        x=torch.from_numpy(dev.images[start:start+batch]).to(device)
        x=normalize(x.permute(0,3,1,2).float()/255.)
        pred=model(x).cpu().numpy()
        for j,row in enumerate(pred):
            gt=dev.targets[start+j]
            stats.push(decode(row),gt[gt[:,2]>0])
    out=stats.metrics()
    out['score']=out['ap50']*.6+out['focus_recall']*.35+out['heading_acc']*.05
    return out


@torch.no_grad()
def blend(slow,fast,step):
    decay=min(.995,1-2./(step+2))
    # Keep all trainable weights and running statistics. Integer batch counters
    # do not enter the evaluation forward pass.
    torch._foreach_lerp_(slow,fast,1.-decay)


def vectors(m):
    return [v for v in m.state_dict().values() if torch.is_floating_point(v)]


def save_model(m,width,path):
    torch.save(dict(width=width,state={k:a.detach().cpu() for k,a in m.state_dict().items()}),path)


def load_model(path):
    weights=torch.load(path,map_location='cpu',weights_only=True)
    m=Lens(weights['width'])
    m.load_state_dict(weights['state'],strict=True)
    return m.eval()


def fit(a):
    check(WIDTH==U and HEIGHT==V,'Pixel scale')
    start=time.monotonic()
    torch.manual_seed(a.seed);np.random.seed(a.seed)
    rng=np.random.default_rng(a.seed)
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    gpu=a.device=='cuda'
    if gpu:check(torch.cuda.is_available() and torch.cuda.is_bf16_supported(),'Requested BF16 GPU')
    device=torch.device(a.device)
    print('Preparing data',a.run,flush=True)
    folder=WORK/'models'/a.run
    folder.mkdir(parents=True,exist_ok=False)
    extra=[]
    if a.extra:
        from enrich import training_clips
        extra=training_clips(a.extra)
    train=Archive('train',step=a.stride,extra=extra)
    if a.joined:
        from units import change_targets
        unit_note=change_targets(train,a.stride)
    dev=Archive('dev',step=a.tune_stride)
    check(not set(train.sources)&set(dev.sources),'Sequence leakage')
    aug=Augment(device)
    m=Lens(a.width)
    if a.initial:m.load_state_dict(load_model(WORK/'models'/a.initial/'best.pt').state_dict(),strict=True)
    m.to(device=device,memory_format=torch.channels_last)
    m.train()
    ema=copy.deepcopy(m).requires_grad_(False).eval()
    slow=vectors(ema);fast=vectors(m)
    opt=torch.optim.AdamW(m.parameters(),lr=a.lr,weight_decay=.02,fused=gpu)
    train_ids=np.arange(len(train))
    if a.screened:
        from screen import selected
        train_ids,proofs=selected(train,a.stride)
    steps=math.ceil(len(train_ids)/a.batch)
    total=a.epochs*steps
    warm=min(steps*2,round(total*.12))
    spec=dict(args=vars(a),n=len(train_ids),n_archived=len(train),n_tuning=len(dev),learning=train.sources,tuning=dev.sources,
              torch=str(torch.__version__),device=torch.cuda.get_device_name() if gpu else 'CPU',
              parameters=sum(v.numel() for v in m.parameters()),
              hashes={k:digest(BASE/k) for k in ('prepare.py','learning.py','model.py','detect.py','boxes.py','train.py')})
    if a.screened:
        spec['proofs']=proofs
        spec['hashes']['screen.py']=digest(BASE/'screen.py')
    if a.initial:
        spec['initial_digest']=digest(WORK/'models'/a.initial/'best.pt')
    if a.joined:
        spec['units']=unit_note
        spec['hashes']['units.py']=digest(BASE/'units.py')
    if a.extra:
        spec['hashes']['enrich.py']=digest(BASE/'enrich.py')
    to_json(folder/'setup.json',spec)
    print('Fit',len(train_ids),'tune',len(dev),'steps',total,'weights',spec['parameters'],spec['device'],flush=True)
    best=-1;choice=0
    history=[]
    for epoch in range(a.epochs):
        begin=time.monotonic()
        order=rng.permutation(train_ids)
        sums=[]
        for bi,at in enumerate(range(0,len(train_ids),a.batch)):
            step=epoch*steps+bi
            factor=(.08+.92*(step+1)/warm) if step<warm else (
                .06+.94*.5*(1+math.cos(math.pi*(step-warm)/max(1,total-warm-1))))
            for group in opt.param_groups:group['lr']=a.lr*factor
            x,y=aug(*train.batch(order[at:at+a.batch],device))
            opt.zero_grad(set_to_none=True)
            with torch.autocast(device_type=a.device,enabled=gpu,dtype=torch.bfloat16):
                raw=m(x)
            v,parts=loss(raw,y)
            v.backward()
            torch.nn.utils.clip_grad_norm_(m.parameters(),10.)
            opt.step()
            blend(slow,fast,step+1)
            sums.append(torch.cat([v.detach().reshape(1),parts]))
            if bi%125==0 and epoch<2:
                print(f'epoch={epoch+1} batch={bi} loss={float(v.detach()):.4f} elapsed={time.monotonic()-begin:.2f}',flush=True)
        losses=torch.stack(sums).mean(0).cpu().numpy()
        if not np.isfinite(losses).all():raise ValueError('Nonfinite loss')
        seconds=time.monotonic()-begin
        score=validate(ema,dev,device,a.batch)
        if score['score']>best:
            best=score['score'];choice=epoch+1
            save_model(ema,a.width,folder/'best.pt')
        if (epoch+1)%5==0 or epoch+1==a.epochs:save_model(ema,a.width,folder/'last.pt')
        elapsed=time.monotonic()-start
        data=dict(epoch=epoch+1,losses=losses.tolist(),train_s=seconds,elapsed_s=elapsed,best=choice,
                  peak_mib=round(torch.cuda.max_memory_allocated()/2**20) if gpu else None,**score)
        print(('{epoch} loss=%.4f AP50={ap50:.4f} recall={focus_recall:.3f} point={contact_mae_px:.2f}px '
               'head={heading_acc:.3f} train={train_s:.1f}s total={elapsed_s:.0f}s best={best} peak={peak_mib}MiB'
               % losses[0]).format(**data),flush=True)
        history.append(data)
        to_json(folder/'curve.json',history)
    to_json(folder/'fit.json',dict(choice=history[choice-1],files={k:digest(folder/k) for k in
            ('best.pt','last.pt','setup.json','curve.json')}))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run')
    p.add_argument('--epochs',type=int,default=28)
    p.add_argument('--seed',type=int,default=41019)
    p.add_argument('--device',choices=('cpu','cuda'),default='cuda')
    p.add_argument('--batch',type=int,default=32)
    p.add_argument('--width',type=int,choices=(16,24,32,48),default=32)
    p.add_argument('--lr',type=float,default=.0025)
    p.add_argument('--stride',type=int,default=1)
    p.add_argument('--tune-stride',type=int,default=8)
    p.add_argument('--screened',action='store_true',help='Drop training frames around unconfirmed bodies')
    p.add_argument('--joined',action='store_true',help='Use visible pixels of each articulated vehicle as one training target')
    p.add_argument('--initial')
    p.add_argument('--extra',nargs='+')
    fit(p.parse_args())
