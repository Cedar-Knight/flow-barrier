"""Optional OpenVINO CPU path for the same FP32 ONNX graph and decoder."""
import cv2
import numpy as np
from detect import U,V,decode,resize


class CpuLens:
    def __init__(self,path,threads=2):
        import openvino as ov
        cv2.setNumThreads(1)
        if not 1<=threads<=8:raise ValueError('Thread budget')
        core=ov.Core()
        graph=core.read_model(str(path))
        if len(graph.inputs)!=1 or list(graph.input(0).shape)!=[1,3,V,U] or graph.input(0).get_any_name()!='rgb':
            raise ValueError('Expect one optical image')
        if len(graph.outputs)!=1 or list(graph.output(0).shape)!=[1,11,V//4,U//4]:
            raise ValueError('Bad output shape')
        settings={'PERFORMANCE_HINT':'LATENCY','NUM_STREAMS':ov.properties.streams.Num(1),
                  'INFERENCE_PRECISION_HINT':'f32','INFERENCE_NUM_THREADS':threads,'ENABLE_CPU_PINNING':False}
        self.model=core.compile_model(graph,'CPU',settings)
        self.request=self.model.create_infer_request()
        self.output=self.model.output(0)
        self.threads=self.model.get_property('INFERENCE_NUM_THREADS')

    def forward(self,tensor):
        return self.request.infer({'rgb':tensor},share_inputs=True,share_outputs=True)[self.output][0]

    def __call__(self,image):
        return decode(self.forward(resize(image)))

class Accelerator:
    """One serialized FP32 or mixed-precision optical executor, outside the game."""
    def __init__(self,path,mode):
        import openvino as ov
        cv2.setNumThreads(1)
        settings={'PERFORMANCE_HINT':'LATENCY'}
        core=ov.Core()
        if mode=='npu':
            name='NPU'
        else:
            if mode not in ('igpu','half'):raise ValueError('Device')
            choices=[s for s in core.available_devices if s.startswith('GPU') and
                'Intel' in str(core.get_property(s,'FULL_DEVICE_NAME')) and
                str(core.get_property(s,'DEVICE_TYPE')).upper().endswith('INTEGRATED')]
            if len(choices)!=1:raise ValueError('Intel integrated GPU required. Found '+str(choices))
            name=choices[0]
            settings['INFERENCE_PRECISION_HINT']='f32' if mode=='igpu' else 'f16'
        self.device=str(core.get_property(name,'FULL_DEVICE_NAME'))
        graph=core.read_model(str(path))
        if len(graph.inputs)!=1 or list(graph.input(0).shape)!=[1,3,V,U] or graph.input(0).get_any_name()!='rgb':
            raise ValueError('Expect one optical image')
        if len(graph.outputs)!=1 or list(graph.output(0).shape)!=[1,11,V//4,U//4]:
            raise ValueError('Bad output shape')
        self.model=core.compile_model(graph,name,settings)
        self.request=self.model.create_infer_request()
        self.output=self.model.output(0)

    def forward(self,tensor):
        return self.request.infer({'rgb':tensor},share_inputs=True,share_outputs=True)[self.output][0]

    def __call__(self,image):
        return decode(self.forward(resize(image)))
