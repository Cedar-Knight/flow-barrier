"""Optional static integer inference. Fit activation ranges on training images."""
import argparse
import json
from pathlib import Path
import numpy as np
import cv2
import onnx
from onnxruntime.quantization import CalibrationDataReader,QuantType,QuantFormat,quantize_static,CalibrationMethod
from onnxruntime.quantization.shape_inference import quant_pre_process
from prepare import select,WORK
from detect import LUT,Detector
from records import check,digest,to_json


class Calibration(CalibrationDataReader):
    def __init__(self,strata,per_clip=8):
        self.entries={}
        self.images=[]
        for k,_ in strata:
            folder=WORK/'pack'/k
            item=json.loads((folder/'index.json').read_text())
            check(item['split']=='train','Training calibration only')
            frames=np.load(folder/'images.npy',mmap_mode='r',allow_pickle=False)
            indices=np.linspace(0,len(frames)-1,per_clip,dtype=int)
            self.entries[k]=dict(frames=indices.tolist(),sha=digest(folder/'index.json'))
            for i in indices:
                x=cv2.LUT(frames[i],LUT)
                self.images.append(np.ascontiguousarray(x.transpose(2,0,1))[None])
        self.rewind()

    def rewind(self):self.source=iter(self.images)
    def get_next(self):
        image=next(self.source,None)
        return None if image is None else {'rgb':image}


def quantize(name,tag,per_clip,extra):
    root=WORK/'models'
    source=root/name/'lens.onnx'
    dest=root/tag
    if dest.exists():raise FileExistsError(dest)
    dest.mkdir(parents=True)
    table=select('train')
    if extra:
        from enrich import training_clips
        table+=training_clips(extra)
    reader=Calibration(table,per_clip)
    floats=dest/'shape.onnx'
    output=dest/'lens.onnx'
    quant_pre_process(str(source),str(floats),skip_symbolic_shape=True)
    quantize_static(str(floats),str(output),reader,quant_format=QuantFormat.QDQ,
        activation_type=QuantType.QInt8,weight_type=QuantType.QInt8,per_channel=True,
        calibrate_method=CalibrationMethod.MinMax,op_types_to_quantize=['Conv'])
    onnx.checker.check_model(str(output))
    trial=Detector(output)
    print(name,source.stat().st_size,tag,output.stat().st_size,len(reader.images),flush=True)
    to_json(dest/'calibration.json',dict(weights=digest(source),model=digest(output),images=reader.entries,
            algorithm='CPU QDQ S8S8, MinMax, Conv only',source=name))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('name')
    p.add_argument('tag')
    p.add_argument('--per-clip',type=int,default=8)
    p.add_argument('--extra',nargs='+')
    a=p.parse_args()
    quantize(a.name,a.tag,a.per_clip,a.extra)
