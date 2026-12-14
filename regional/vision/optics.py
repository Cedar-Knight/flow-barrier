"""Pinhole geometry. Only intrinsics and measured mount pose enter this module."""
from dataclasses import dataclass
from math import radians, tan, cos, sin
import numpy as np


W,H=640,360
BYTES=W*H*3


@dataclass(frozen=True)
class Camera:
    height: float
    pitch: float
    fov: float
    offset: float=0.
    width: int=W
    height_px: int=H

    @classmethod
    def at(cls,values):
        return cls(*(float(values[k]) for k in ('height','pitch','fov','offset')))

    @property
    def focal(self):return .5*self.height_px/tan(.5*radians(self.fov))

    def project(self,xyz):
        """Road coordinates right, up and forward to top-left image x, y and depth."""
        p=radians(self.pitch);c=cos(p);s=sin(p)
        x,y,z=np.moveaxis(np.asarray(xyz),-1,0)
        d=c*z+s*(self.height-y)
        with np.errstate(divide='ignore',invalid='ignore'):
            u=.5*self.width+self.focal*(x-self.offset)/d
            v=.5*self.height_px+self.focal*((self.height-y)*c-z*s)/d
        return np.stack([u,v,d],axis=-1)

    def intersect(self,uv):
        """Intersect a ray through an image point with the surveyed road plane."""
        p=radians(self.pitch);c=cos(p);s=sin(p)
        u,v=np.moveaxis(np.asarray(uv),-1,0)
        dy=(v-self.height_px*.5)/self.focal
        dx=(u-self.width*.5)/self.focal
        with np.errstate(divide='ignore',invalid='ignore'):
            d=np.where(s+c*dy>.005,self.height/(s+c*dy),np.nan)
        return np.stack([self.offset+dx*d,(c-s*dy)*d],axis=-1)

    def near(self,lateral=0.):
        ground=self.intersect([[0,self.height_px]])[0,1]
        p=radians(self.pitch)
        corner=(2*self.focal*abs(lateral-self.offset)/self.width-self.height*sin(p))/cos(p)
        return max(ground,corner)


def exercise():
    rng=np.random.default_rng(19833)
    xz=rng.uniform([-12,6],[12,60],(2048,2))
    xyz=np.insert(xz,1,0,axis=1)
    scores=[]
    for height,angle,fov in [(8.5,23,43),(11,26,45),(7,19,49)]:
        for offset in [-5,-3,0,3,5]:
            cam=Camera(height,angle,fov,offset)
            uv=cam.project(xyz)
            err=np.linalg.norm(cam.intersect(uv[:,:2])-xz,axis=1)
            if err.max()>1e-8:raise RuntimeError(err.max())
            stale=Camera(height,angle,fov).intersect(uv[:,:2])
            if not np.allclose(np.abs(stale[:,0]-xz[:,0]),abs(offset)):raise RuntimeError('Stale projection')
            scores.append(err.max())
    print(len(scores)*len(xz),'points. Max numerical error',max(scores))


if __name__=='__main__':exercise()
