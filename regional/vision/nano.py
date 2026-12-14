"""Optional off-the-shelf COCO probe, no model bundled.

Reimplements the published 0.1.1rc0 YOLOX-Nano ONNX interface (Megvii,
Apache-2.0). The benchmark takes the maximum vehicle class score. It supplies
neither parked flags nor heading. Contact is a fixed fraction of the box.
"""
import hashlib
from pathlib import Path
import numpy as np
import cv2
from detect import W,H,MAX,MIN_SCORE,EMPTY,suppress

URL='https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx'
SHA='c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d'


class Nano:
    def __init__(self,path,threads=2):
        import onnxruntime as ort
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=SHA:raise ValueError('Nano release changed')
        cv2.setNumThreads(1)
        op=ort.SessionOptions()
        op.intra_op_num_threads=threads;op.inter_op_num_threads=1
        op.add_session_config_entry('session.intra_op.allow_spinning','0')
        self.net=ort.InferenceSession(str(path),sess_options=op,providers=['CPUExecutionProvider'])
        self.ratio=416./W
        self.batch=np.full((416,416,3),114,np.uint8)
        self.names=[p.name for p in self.net.get_inputs()]
        if self.names!=['images']:raise ValueError(self.names)
        stride=[];cell=[]
        for scale in (8,16,32):
            width=416//scale
            grid=np.indices((width,width),dtype=np.float32)[::-1].reshape(2,-1).T
            cell.append(grid)
            stride.append(np.full((len(grid),1),scale/self.ratio,np.float32))
        self.step=np.vstack(stride);self.cells=np.vstack(cell)

    def __call__(self,rgb):
        h=int(H*self.ratio)
        cv2.resize(rgb[:,:,::-1],(416,h),dst=self.batch[:h],interpolation=cv2.INTER_LINEAR)
        img=np.ascontiguousarray(self.batch.transpose(2,0,1),np.float32)[None]
        raw=self.net.run(None,{'images':img})[0][0]
        if raw.shape!=(3549,85) or not np.isfinite(raw).all():raise ValueError('Nano output')
        prob=raw[:,4]*np.max(raw[:,[7,8,10,12]],axis=1)
        q=np.flatnonzero(prob>=MIN_SCORE)
        if not len(q):return EMPTY.copy()
        q=q[np.argsort(-prob[q],kind='stable')[:320]]
        mid=(raw[q,:2]+self.cells[q])*self.step[q]
        wh=np.exp(raw[q,2:4].clip(-8,8))*self.step[q]
        a=np.maximum(mid-wh*.5,0)
        b=np.minimum(mid+wh*.5,[W,H])
        ok=((b-a).min(axis=1)>=3)&((b-a).prod(axis=1)>=54)
        contact=a+(b-a)*[.5,.76]
        attr=np.zeros((len(q),3),np.float32);attr[:,2]=.5
        det=np.column_stack((a,b,prob[q],contact,attr)).astype(np.float32)
        return suppress(det[ok],limit=.5)[:MAX]
