"""Training only. Synchronized image, box, contact and silhouette transforms."""
import json
import numpy as np
import torch
import torch.nn.functional as F
from prepare import WIDTH,HEIGHT,STRIDE,M,N,TARGET,MAX_OBJECTS,WORK,select
from optics import W,H
from records import check,digest


class Archive:
    def __init__(self,split,step=1,keys=None,extra=()):
        self.sources={}
        archive=[]
        for key,info in select(split,keys)+list(extra):
            p=WORK/'pack'/key;note=p/'index.json'
            ref=json.loads(note.read_text(encoding='ascii'))
            if ref['split']!=split or ref['key']!=key or info['count']!=ref['n']:raise ValueError('Split')
            if any(digest(p/k)!=h for k,h in ref['files'].items()):raise ValueError('Changed cache')
            self.sources[key]=digest(note)
            arrays=[np.load(p/(k+'.npy'),mmap_mode='r',allow_pickle=False)[::step] for k in ('images','targets','seg')]
            archive.append(arrays)
        self.keys=np.concatenate([np.repeat(k,len(q[0])) for k,q in zip(self.sources,archive)])
        self.images,self.targets,self.seg=[np.concatenate(group) for group in zip(*archive)]
        check(self.images.shape[1:]==(HEIGHT,WIDTH,3) and self.targets.shape[1:]==(MAX_OBJECTS,len(TARGET)) and
              self.seg.shape[1:]==(N,M),'Batch size')
        self.capacity=int((self.targets[:,:,2]>0).sum(axis=1).max())
        self.targets=self.targets[:,:self.capacity].copy()

    def batch(self,idx,device):
        return [torch.from_numpy(v[idx]).to(device=device,non_blocking=True) for v in (self.images,self.targets,self.seg)]

    def __len__(self):return len(self.keys)


def transform_grid(h,w,device):
    y,x=torch.meshgrid((torch.arange(h,device=device)+.5)/h,(torch.arange(w,device=device)+.5)/w,indexing='ij')
    return torch.stack((x*2-1,y*2-1),dim=-1).unsqueeze(0)


def normalize(x):
    return (x+.012).sqrt()*2.4-1.45


class Augment:
    def __init__(self,device):
        self.pixels=transform_grid(HEIGHT,WIDTH,device)
        self.coarse=transform_grid(N,M,device)
        self.size=torch.tensor([W,H],device=device,dtype=torch.float32)
        self.dim=torch.tensor([M,N],device=device,dtype=torch.float32)
        self.bias=torch.tensor([0.,.26],device=device)
        y,x=torch.meshgrid(torch.arange(-6,7,device=device),torch.arange(-6,7,device=device),indexing='ij')
        self.kernel=torch.stack((x.flatten(),y.flatten()),dim=-1)

    @torch.no_grad()
    def __call__(self,image,target,seg,augment=True):
        b=len(image)
        x=image.permute(0,3,1,2).float()/255.
        s=seg[:,None].float()/255.
        a=target[:,:,:2]/self.size
        z=target[:,:,2:4]/self.size
        foot=target[:,:,4:6]/self.size
        if augment:
            r=torch.rand((b,1,15),device=image.device)
            zoom=.82+.45*r[:,:,:1]+(r[:,:,1:3]-.5)*.16
            flip=torch.where(r[:,:,3:4]<.45,-1.,1.)
            factor=torch.cat((flip*zoom[:,:,:1],zoom[:,:,1:]),dim=-1)
            offset=(r[:,:,4:6]-.5)*.205
            scale=1/factor[:,None]
            move=-2*offset[:,None]*scale
            x=F.grid_sample(x,self.pixels*scale+move,mode='bilinear',padding_mode='border',align_corners=False)
            s=F.grid_sample(s,self.coarse*scale+move,mode='bilinear',padding_mode='border',align_corners=False)
            shift=.5-.5*factor+offset
            p=a*factor+shift;q=z*factor+shift
            a=torch.minimum(p,q);z=torch.maximum(p,q)
            foot=foot*factor+shift
            gamma=.65+r[:,:,6:7]*.85
            gain=(.68+r[:,:,7:8]*.65)*(.86+r[:,:,8:11]*.28)
            color=gain.transpose(1,2).unsqueeze(-1)
            pedestal=(r[:,:,11:12]-.35)*.063
            x=((x+.0001).pow(gamma.unsqueeze(-1))*color+pedestal.unsqueeze(-1)).clamp(0.,1.)
            # Random grayscale mixing and low-amplitude signal noise.
            mix=(r[:,:,12:13].square()*.52).unsqueeze(-1)
            x=x+(x.mean(1,keepdim=True)-x)*mix
            x=(x+torch.randn_like(x)*r[:,:,13:14].unsqueeze(-1)*.013).clamp(0.,1.)
        box=(z-a).clamp(min=1e-6)
        visible=(z.clamp(0,1)-a.clamp(0,1)).clamp(min=0).prod(dim=-1)/box.prod(dim=-1)
        a=a.clamp(0,1)*self.dim
        z=z.clamp(0,1)*self.dim
        centre=(a+z)*.5
        wh=(z-a).clamp(min=.01)
        valid=(target[:,:,2]>0)&(visible>.58)&(wh.amin(dim=-1)>.58)
        cell=centre.floor().long()
        pos=cell[:,:,1].clamp(0,N-1)*M+cell[:,:,0].clamp(0,M-1)
        regression=torch.cat((centre-cell-.5,(wh/6).log(),((foot*self.dim-centre)/wh-self.bias).clamp(-.8,.8)*5),dim=-1)
        kinds=torch.stack(((target[:,:,6]==2).float(),(target[:,:,6]==1).float(),(target[:,:,7]>0).float()),dim=-1)
        weight=valid.float()*(1+target[:,:,8]*.6)
        p=cell[:,:,None,:]+self.kernel
        ok=(p[:,:,:,0]>=0)&(p[:,:,:,0]<M)&(p[:,:,:,1]>=0)&(p[:,:,:,1]<N)&valid[:,:,None]
        sigma=(wh*.155).clamp(.5,2.15)[:,:,None,:]
        value=(-.5*(self.kernel/sigma).square().sum(-1)).exp()*ok
        index=(p[:,:,:,1]*M+p[:,:,:,0]).clamp(0,N*M-1)
        heat=x.new_zeros((b,M*N))
        heat.scatter_reduce_(1,index.flatten(1),value.flatten(1),reduce='amax',include_self=True)
        return normalize(x).contiguous(memory_format=torch.channels_last),(heat,pos,regression,kinds,weight,s)


def loss(raw,labels):
    heat,index,reg,kinds,weight,mask=labels
    out=raw.float()
    pred=out[:,0].flatten(1)
    prob=pred.sigmoid()
    hit=(heat==1).float()
    count=hit.sum().clamp_min(1.)
    score=(-(1-prob).square()*F.logsigmoid(pred)*hit-
            prob.square()*F.logsigmoid(-pred)*(1-heat).pow(4)).sum()/count
    attr=out[:,1:10].flatten(2).gather(2,index[:,None,:].expand(-1,9,-1)).transpose(1,2)
    cost=F.smooth_l1_loss(attr[:,:,:6],reg,reduction='none',beta=.12)
    den=weight.sum().clamp_min(1.)
    avg=(cost*weight.unsqueeze(-1)).sum((0,1))/den
    kind=(F.binary_cross_entropy_with_logits(attr[:,:,6:],kinds,reduction='none')*weight.unsqueeze(-1)).sum((0,1))/den
    cover=F.binary_cross_entropy_with_logits(out[:,10:11],mask,reduction='none')
    aux=(cover*(1+mask*4)).mean()
    result=torch.stack((score,avg[:2].sum(),avg[2:4].sum(),avg[4:6].sum(),kind[0],kind[1],kind[2],aux))
    weights=out.new_tensor([1.,1.6,1.75,.6,.4,.35,.25,.65])
    return (result*weights).sum(),result.detach()
