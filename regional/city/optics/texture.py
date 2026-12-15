"""Reject missing game geometry with RGB alone. No external map or vehicle lookup."""
import numpy as np

def scene_ok(rgb):
    if rgb.shape!=(360,640,3) or rgb.dtype!=np.uint8:return False
    sample=rgb[::12,::12]
    if not (float(np.std(sample))>=5.0 and 3.0<float(sample.mean())<252.):return False
    # Distant unsubmitted meshes leave a flat patch with different R, G and B
    # values. Across-channel variance by itself is therefore insufficient.
    road=rgb[217:333:5,64:-64:4].astype(np.int16)
    detail=np.abs(np.diff(road,axis=1)).mean(axis=(1,2))
    return bool(float(np.median(detail))>=.5)
