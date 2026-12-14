"""Compile-time substitution for an independent, non-image comparison only."""
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[1]
sys.path.insert(0,str(SOURCE))
from compose import DEST,replace
ACTUAL=SOURCE/'src'
TARGET=DEST.parent/'counter-source'


def write(name,text,data):
    out=TARGET/name
    if not name.endswith('.cs'):raise ValueError(name)
    out.write_text(text,encoding='utf8',newline='\n')
    data[name]=hashlib.sha256(out.read_bytes()).hexdigest()


def main():
    TARGET.mkdir(exist_ok=True)
    data={}
    for src in DEST.glob('*.cs'):
        text=src.read_text(encoding='utf8')
        if src.stem=='Corridor':
            text=replace(text,'            BuildColumns();\n','')
            text=replace(text,'            Columns(s);\n','')
        if src.stem=='Traffic':
            text=replace(text,'            public float progress;',
                              '            public float progress,previousCounter=999;\n'
                              '            public readonly float[] ring=new float[16];')
            line='                        ScorePosition(t,tr.idx,tr.d,x,pos.z-Stage.Origin.z-Stage.Middle(1));'
            text=replace(text,line,'                        sensor.Observe(tr.previousCounter,x,tr.d,tr.ring[t%16]);\n'
                                   '                        tr.ring[t%16]=x;tr.previousCounter=x;\n'+line)
        if src.stem=='Interface':
            text=replace(text,'潮汐车道  /  视觉','独立计数对照')
            text=replace(text,'中央相机，同时看两个方向。','游戏内全断面计数，测量上限参考。')
            text=replace(text,'用画面判断需求，单独确认车道清空。','独立进程，未启用图像控制。')
            text=text.replace('镜头协同','断面协同').replace('双镜','双断面').replace('单镜','单断面').replace('五镜','五断面')
        if src.stem=='Results':text=text.replace('镜头协同','断面协同').replace('单镜头','单断面')
        write(src.name,text,data)
    control=(ACTUAL/'OpticalRun.cs').read_text(encoding='utf8').replace('OpticalPipe','FixedCounters')
    control=replace(control,'            policy=new OpticalPolicy();',
        '            policy=new OpticalPolicy();\n            sensor.Begin(singleCamera);')
    control=replace(control,'            var input=new CounterWindow[n];',
        '            sensor.Close(time);\n            var input=new CounterWindow[n];')
    write('CounterRun.cs',control,data)
    source=(ACTUAL/'MedianView.cs').read_text(encoding='utf8')
    profile=source[source.index('    internal static class Profile'):]
    profile=replace(profile,'return "Vision"+Count(single);','return "Counter"+Count(single);')
    profile=replace(profile,'Optical site','Physical site')
    write('Profile.cs','using System;\nnamespace TidalSight {\n'+profile,data)
    for name in ('ArrivalSeed.cs','OpticalPolicy.cs'):
        write(name,(ACTUAL/name).read_text(encoding='utf8'),data)
    write('FixedCounters.cs',(HERE/'FixedCounters.cs').read_text(encoding='utf8'),data)
    if set(data)!={p.name for p in TARGET.glob('*.cs')}:raise ValueError('Foreign code in reference build')
    if any(s in p.read_text(encoding='utf8') for p in TARGET.glob('*.cs')
           for s in ('class OpticalPipe','class MedianView','worker.py','class ExposureCheck','class Preview')):
        raise ValueError('Camera in non-image reference')
    mark=dict(template=hashlib.sha256((DEST/'manifest.json').read_bytes()).hexdigest(),built=data,
              builder=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    (TARGET/'manifest.json').write_text(json.dumps(mark,sort_keys=True,indent=2)+'\n',encoding='ascii',newline='\n')


if __name__=='__main__':main()
