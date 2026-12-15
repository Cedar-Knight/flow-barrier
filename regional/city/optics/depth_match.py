"""One-to-one occupancy audit, independent of detection and control."""
import numpy as np
from scipy.optimize import linear_sum_assignment

def pair(predicted,boxes):
    """Return prediction index to (box index, IoU). Maximise counts first."""
    if len(predicted)==0 or len(boxes)==0:return {}
    a=np.array(predicted,dtype=float)
    b=np.array(boxes,dtype=float)
    for x in (a,b):
        if x.ndim!=2 or x.shape[1]!=4 or not np.isfinite(x).all() or np.any(x[:,2:]<=x[:,:2]):
            raise ValueError('Box coordinates')
    lo=np.maximum(a[:,None,:2],b[None,:,:2])
    hi=np.minimum(a[:,None,2:],b[None,:,2:])
    common=np.maximum(0,hi-lo).prod(axis=-1)
    area_a=(a[:,2:]-a[:,:2]).prod(axis=1)[:,None]
    area_b=(b[:,2:]-b[:,:2]).prod(axis=1)[None,:]
    overlap=common/(area_a+area_b-common)
    weights=np.where(overlap>=.5,overlap+min(len(a),len(b))+1,0.)
    r,c=linear_sum_assignment(-weights)
    return {int(i):(int(j),float(overlap[i,j])) for i,j in zip(r,c) if weights[i,j]}

def role(r):
    if int(r['role'])==2:return 'parked'
    if int(r['role'])==1:return 'trailer'
    if int(r['role'])!=0:raise ValueError('Unknown body')
    if abs(float(r['x']))>9 or abs(float(r['y']))>=3 or not 14<=float(r['z'])<40 or abs(float(r['fz']))<=.75:
        return 'outside'
    return 'road'

def match(truth,observations,light):
    visible=[a for a in truth if int(a['keep'])]
    boxes=[[float(r[k]) for k in ('x0','y0','x1','y1')] for r in visible]
    pairs=pair([r['box'] for r in observations],boxes)
    recognized={}
    outputs=[]
    for j,obs in enumerate(observations):
        label='unmatched';slot=None;iou=None
        if j in pairs:
            index,iou=pairs[j]
            item=visible[index]
            slot=int(item['slot'])
            label=role(item)
            if label=='road' and int(obs['sign'])!=(1 if float(item['x'])>0 else -1):label='direction'
            recognized[slot]=label
        outputs.append(dict(item=j,slot=slot,reason=label,stopped=int(obs['stopped']),extra=int(obs['weak']),
            side=obs['sign'],iou=round(iou,5) if iou is not None else None,
            **dict(zip(('x0','y0','x1','y1'),map(float,obs['box']),strict=True))))
    vehicles=[]
    for r in truth:
        if role(r)!='road':continue
        slot=int(r['slot'])
        keep=int(r['keep'])
        partial=bool(int(r['occluded']) or int(r['clipped']))
        signal=light[slot] if keep else None
        group=('obscured' if partial else 'clear') if keep else ('hidden' if not int(r['pixels']) else 'excluded')
        vehicles.append(dict(slot=slot,track=int(r['track']),sign=1 if float(r['x'])>0 else -1,
            group=group,visibility=r['visibility'],keep=keep,reason=r['reason'],luma=signal,
            brightness=('dark' if signal<90 else 'light') if signal is not None else 'unscored',
            found=int(recognized.get(slot)=='road'),wrong=int(recognized.get(slot)=='direction')))
    if sum(r['found'] for r in vehicles)!=sum(r['reason']=='road' for r in outputs):raise ValueError('Unbalanced match')
    return vehicles,outputs

def aggregate(vehicles,outputs,frames):
    groups=[]
    for label,key in [('all',None),('clear','group'),('obscured','group'),('hidden','group'),('excluded','group'),
                      ('dark','brightness'),('light','brightness')]:
        subset=[r for r in vehicles if not key or r[key]==label]
        hits=sum(r['found'] for r in subset)
        groups.append(dict(group=label,support=len(subset),correct=hits,
            pct=round(100*hits/len(subset),3) if subset else None))
    notes=[]
    for label in ('road','direction','outside','trailer','parked','unmatched'):
        selected=[r for r in outputs if r['reason']==label]
        notes.append(dict(reason=label,observations=len(selected),stopped=sum(r['stopped'] for r in selected),
                     persistent_only=sum(r['extra'] for r in selected)))
    if sum(r['observations'] for r in notes)!=len(outputs) or sum(r['ground'] for r in frames)!=len(vehicles):
        raise ValueError('Error counts')
    return groups,notes
