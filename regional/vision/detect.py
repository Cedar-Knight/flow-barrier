"""Pixel-only detection. No access to camera origin, world or simulator tables."""
import cv2
import numpy as np
from optics import H,W


FIELD='u0 v0 u1 v1 confidence u v parked trailer away'.split()
U,V=384,224
MIN_SCORE=.045
MAX=64
LUT=(np.sqrt(np.arange(256,dtype=np.float32)/255+.012)*2.4-1.45)
EMPTY=np.zeros((0,len(FIELD)),np.float32)


def resize(rgb):
    if rgb.shape!=(H,W,3) or rgb.dtype!=np.uint8:raise ValueError('RGB24 frame')
    img=cv2.resize(rgb,(U,V),interpolation=cv2.INTER_AREA)
    return np.ascontiguousarray(cv2.LUT(img,LUT).transpose(2,0,1)[None])


def logistic(x):
    return 1./(1.+np.exp(-np.clip(x,-24.,24.)))


def overlap(a,b):
    a=a[:,:4];b=b[:,:4]
    area1=np.maximum(0,a[:,2:]-a[:,:2]).prod(axis=1)
    area2=np.maximum(0,b[:,2:]-b[:,:2]).prod(axis=1)
    inter=np.maximum(0,np.minimum(a[:,None,2:],b[None,:,2:])-np.maximum(a[:,None,:2],b[None,:,:2])).prod(axis=2)
    return inter/np.maximum(1e-5,area1[:,None]+area2[None,:]-inter)


def suppress(array,limit=.58):
    if len(array)<2:return array
    remaining=np.ones(len(array),bool)
    iou=np.triu(overlap(array,array)>limit,k=1)
    for j in np.flatnonzero(iou.any(axis=1)):
        if remaining[j]:remaining[iou[j]]=False
    return array[remaining]


def decode(tensor,minimum=MIN_SCORE):
    if tensor.shape!=(11,V//4,U//4) or not np.isfinite(tensor).all():raise ValueError('Invalid lens model')
    heat=tensor[0]
    y,x=np.nonzero((heat>=cv2.dilate(heat,np.ones((3,3),np.uint8)))&(heat>=np.log(minimum/(1-minimum))))
    if not len(x):return EMPTY.copy()
    pick=np.argsort(-heat[y,x],kind='stable')[:MAX]
    y=y[pick];x=x[pick]
    raw=tensor[:,y,x].T
    scale=np.array([W*4/U,H*4/V],np.float32)
    center=(np.stack((x,y),axis=1)+.5+raw[:,1:3].clip(-.65,.65))*scale
    size=np.exp(raw[:,3:5].clip(-2.7,2.9))*6*scale
    low=np.maximum(0,center-size*.5)
    high=np.minimum([W,H],center+size*.5)
    contact=center+(raw[:,5:7].clip(-3.5,3.5)/5.+[0,.26])*size
    keep=((high-low).min(axis=1)>=3)&((high-low).prod(axis=1)>=54)
    rows=np.column_stack((low,high,logistic(raw[:,0]),contact,logistic(raw[:,7:10])))
    return suppress(rows[keep].astype(np.float32))


class Detector:
    def __init__(self,path,threads=2):
        import onnxruntime as ort
        cv2.setNumThreads(1)
        args=ort.SessionOptions()
        args.intra_op_num_threads=threads
        args.inter_op_num_threads=1
        args.add_session_config_entry('session.intra_op.allow_spinning','0')
        self.net=ort.InferenceSession(str(path),sess_options=args,providers=['CPUExecutionProvider'])
        if [(v.name,v.shape,v.type) for v in self.net.get_inputs()]!=[('rgb',[1,3,V,U],'tensor(float)')]:
            raise ValueError('Expected one RGB tensor')

    def __call__(self,rgb):
        return decode(self.net.run(None,{'rgb':resize(rgb)})[0][0])
