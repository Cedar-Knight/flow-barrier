"""Create an isolated 2.1 checkout to repeat the 2.0 road with corrected speed.

The original game sources, factor records and 2.0 reproduction directory stay
untouched. No modification to the regional policy or the motion generator.
"""
import argparse
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
SHOW=HERE.parent
ROOT=SHOW.parents[1]
BASE=ROOT/'build/regional/cadence'
WORK=BASE/'build/regional/show'
DEST=BASE/'regional/show'


def change(body,before,after,count=1):
    if body.count(before)!=count:raise ValueError('Missing or ambiguous source '+before)
    return body.replace(before,after)


def edit(name,body):
    if name=='src/Assembly.cs':
        body=change(body,'2.0.0.0','2.1.0.0',2)
    elif name=='src/Traffic.cs':
        body=change(body,'            public float progress;', '''            public float progress;
            // The native car position updates by blocks. Estimate speed
            // from a whole refresh cycle. This buffer stays at the sensor.
            public readonly float[] history=new float[16];
            public int samples;''')
        body=change(body,'                        detectors.Observe(beforeX,x,tr.d,test.current);','''                        float lag=tr.samples>=16?tr.history[t%16]:beforeX;
                        detectors.Observe(beforeX,x,tr.d,test.current,lag,tr.samples>=16);
                        tr.history[t%16]=x;tr.samples++;
#if SHOW_TEST
                        trace.WriteLine(t+","+tr.idx+","+tr.d+","+x.ToString("R",Host.Inv));
#endif''')
    elif name=='src/Detectors.cs':
        body=change(body,'Observe(float before,float current,int direction,int split)',
                    'Observe(float before,float current,int direction,int split,float earlier,bool ready)')
        body=change(body,'                double v=Math.Max(0,now-prior);','''                if(!ready)throw new Exception("Incomplete native speed sample");
                double v=Math.Abs(current-earlier)/16.0;''')
    elif name=='src/RoadRun.cs':
        body=change(body,'        private Detectors detectors;','''        private Detectors detectors;
#if SHOW_TEST
        private StreamWriter trace;
#endif''')
        body=change(body,'            moments=new StreamWriter(Path.Combine(path,"stations.csv"));','''            moments=new StreamWriter(Path.Combine(path,"stations.csv"));
#if SHOW_TEST
            trace=new StreamWriter(Path.Combine(path,"cadence.csv"));
            trace.WriteLine("t,trip,d,x");
#endif''')
        body=change(body,'        private void CloseLog(){','''        private void CloseLog(){
#if SHOW_TEST
            if(trace!=null){trace.Dispose();trace=null;}
#endif''')
    elif name=='dev/CheckRelease.ps1':
        body=change(body,"'2.0.0.0'","'2.1.0.0'")
    return body


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


RENEWED=ROOT/'build/regional/renewed'


def after_return(name,body):
    if name=='src/Assembly.cs':return change(body,'2.1.0.0','2.1.1.0',2)
    if name=='dev/CheckRelease.ps1':return change(body,"'2.1.0.0'","'2.1.1.0'")
    if name=='src/RoadRun.cs':
        return change(body,'            if(a.close<0 && a.current!=a.target) {','''            // Consume the ballot only at the tick that created it. A vote
            // cast while returning cannot start a new loan at opening + 1.
            if(a.close<0 && a.current!=a.target && (cancel||time%(entryRule?256:Detectors.Interval)==0)) {''')
    return body


def generate(fresh=False):
    base=RENEWED if fresh else BASE
    destination=base/'regional/show'
    paths=list((SHOW/'src').glob('*.cs'))
    paths+=[SHOW/p for p in ('Build.ps1','Launch.ps1','Install.ps1','Uninstall.cmd','使用说明.md',
                            'dev/Playback.cs','dev/MenuSmoke.cs','dev/Stamp.ps1','dev/Exercise.ps1',
                            'dev/CheckRelease.ps1','dev/TestInstall.ps1','dev/ReleaseCheck.ps1','dev/package.py')]
    paths+=[ROOT/'启动分节护栏.cmd',ROOT/'regional/control/Policy.cs']
    state={}
    for f in paths:
        key=f.relative_to(ROOT)
        path=base/key
        src=f.read_bytes()
        if f.is_relative_to(SHOW) and f.suffix in ('.ps1','.cs'):
            text=edit(f.relative_to(SHOW).as_posix(),src.decode('utf8').replace('\r',''))
            if fresh:text=after_return(f.relative_to(SHOW).as_posix(),text)
            data=text.encode('utf8')
        elif f.name=='使用说明.md':
            heading=('2.1.1 换向复核和计速修正' if fresh else '2.1 计速修正')
            extra='复开后，新的借道只能由新一轮投票触发。' if fresh else ''
            data=('# '+heading+'\n\n这份单独复测的版本按 16 个模拟帧计算车速。'+extra+'每个观测窗口仍为 128 帧，'
                  '流量过线规则、护栏、对照道路及清空检查不变。下列 2.0 的控制说明仍适用。\n\n').encode()+src
        else:data=src
        path.parent.mkdir(exist_ok=True,parents=True)
        if not path.exists() or path.read_bytes()!=data:path.write_bytes(data)
        state[key.as_posix()]=dict(original=sha(f),version21=sha(path))
    if {p.name for p in (destination/'src').glob('*.cs')}!={p.name for p in (SHOW/'src').glob('*.cs')}:
        raise ValueError('Unexpected program source')
    note=dict(files=state,generator=sha(Path(__file__)),scope='2.1 non-image native reference')
    if fresh:note['scope']='2.1.1 full-cycle speed and fresh decisions'
    (base/'sources.json').write_text(json.dumps(note,indent=2,sort_keys=True)+'\n',encoding='ascii',newline='\n')
    print('Verified',len(paths),'sources. Built correction tree at',base)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--fresh',action='store_true',help='Build a separate Tidal 2.1.1 tree')
    generate(cli.parse_args().fresh)
