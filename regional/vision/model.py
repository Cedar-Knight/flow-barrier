"""An original single-class centre detector for one small fixed game view.

A stride-four heatmap follows the Objects as Points formulation (Zhou et al.).
All weights are fitted here. Pixels are the only model input. The final map is
centre, sub-cell x/y, log width/height, contact x/y, parked, trailer, heading
and auxiliary vehicle coverage. The auxiliary map need not be decoded at run time.
"""
import torch
from torch import nn
import torch.nn.functional as F


class Conv(nn.Sequential):
    def __init__(self,ci,co,stride=1,size=3,act=True):
        super().__init__(nn.Conv2d(ci,co,size,stride,(size-1)//2,bias=False),
                         nn.BatchNorm2d(co),nn.SiLU(inplace=True) if act else nn.Identity())


class Block(nn.Module):
    def __init__(self,channels):
        super().__init__()
        self.body=nn.Sequential(Conv(channels,channels),Conv(channels,channels,act=False))
        self.act=nn.SiLU(inplace=True)

    def forward(self,x):
        return self.act(x+self.body(x))


class Lens(nn.Module):
    def __init__(self,width=32):
        super().__init__()
        c=width;d=width*3//2;e=width*5//2;f=width*3
        self.level4=nn.Sequential(Conv(3,c//2,2),Conv(c//2,c,2),Block(c))
        self.level8=nn.Sequential(Conv(c,d,2),Block(d),Block(d))
        self.level16=nn.Sequential(Conv(d,e,2),Block(e),Block(e))
        self.level32=nn.Sequential(Conv(e,f,2),Block(f),Conv(f,e,size=1))
        self.fuse16=Conv(e,d)
        self.fuse8=Conv(d,c)
        self.fuse4=nn.Sequential(Conv(c,c),Block(c))
        self.heat=nn.Sequential(Conv(c,c),nn.Conv2d(c,2,1))
        self.box=nn.Sequential(Conv(c,c),nn.Conv2d(c,9,1))
        with torch.no_grad():
            self.heat[-1].bias[:] = torch.tensor([-4.4,-2.2])
            self.box[-1].bias.zero_()
            self.box[-1].bias[6:8] = torch.tensor([-1.9,-3.4])

    def forward(self,x):
        a=self.level4(x)
        b=self.level8(a)
        c=self.level16(b)
        d=self.level32(c)
        c=self.fuse16(c+F.interpolate(d,scale_factor=2,mode='nearest'))
        b=self.fuse8(b+F.interpolate(c,scale_factor=2,mode='nearest'))
        y=self.fuse4(a+F.interpolate(b,scale_factor=2,mode='nearest'))
        s=self.heat(y)
        return torch.cat((s[:,:1],self.box(y),s[:,1:]),dim=1)
