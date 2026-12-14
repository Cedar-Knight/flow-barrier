"""Image-space matching, used only for tuning and independent scoring."""
import numpy as np
from detect import overlap


def correspond(pred,target,threshold=.5):
    """Targets are the visible-area boxes, detections are sorted by descending score."""
    match=np.full(len(pred),-1,np.int32)
    if len(target) and len(pred):
        iou=overlap(pred,target)
        for i in np.flatnonzero(iou.max(axis=1)>=threshold):
            k=iou[i].argmax()
            if iou[i,k]>=threshold:
                match[i]=k
                iou[:,k]=-1
    return match


class Measures:
    def __init__(self):
        self.total=0
        self.data=[]
        self.n=0
        self.focus=self.focus_hit=self.contact=self.abs_count=0.
        self.park=self.trailer=self.head=self.nhead=0

    def push(self,dets,truth,cut=.3):
        """truth columns x0,y0,x1,y1,contact x/y,role,heading z,in counting area."""
        hit=correspond(dets,truth)
        self.data.append(np.column_stack((dets[:,4],(hit>=0).astype(float))))
        self.total+=len(truth)
        self.n+=1
        self.abs_count+=abs(int((dets[:,4]>=cut).sum())-len(truth))
        self.focus+=float(truth[:,8].sum())
        keep=(dets[:,4]>=cut)&(hit>=0)
        gt=truth[hit[keep]];v=dets[keep]
        if len(gt):
            sel=gt[:,8]>0
            self.focus_hit+=int(sel.sum())
            self.contact+=float(np.linalg.norm(v[sel,5:7]-gt[sel,4:6],axis=-1).sum())
            self.park+=int(((gt[:,6]==2)==(v[:,7]>.5)).sum())
            self.trailer+=int(((gt[:,6]==1)==(v[:,8]>.5)).sum())
            direct=sel&(np.abs(gt[:,7])>.75)
            self.head+=int(((gt[direct,7]>0)==(v[direct,9]>.5)).sum())
            self.nhead+=int(direct.sum())
        return hit

    def metrics(self,cut=.3):
        s=np.concatenate(self.data) if self.data else np.zeros((0,2))
        order=s[np.argsort(-s[:,0],kind='stable')]
        tp=np.cumsum(order[:,1])
        recall=tp/max(self.total,1)
        precision=tp/np.arange(1,len(tp)+1)
        envelope=np.maximum.accumulate(precision[::-1])[::-1]
        ap=float(np.sum(order[:,1]*envelope)/max(1,self.total))
        n=int((order[:,0]>=cut).sum())
        true=int(tp[n-1]) if n else 0
        return dict(ap50=ap,precision=true/max(1,n),recall=true/max(1,self.total),tp=true,predicted=n,
                    ground=self.total,focus_recall=self.focus_hit/max(1.,self.focus),focus=int(self.focus),
                    focus_hit=int(self.focus_hit),contact_mae_px=self.contact/max(1.,self.focus_hit),
                    count_mae=self.abs_count/max(1,self.n),park_acc=self.park/max(1,true),
                    trailer_acc=self.trailer/max(1,true),heading_acc=self.head/max(1,self.nhead),n=self.n)
