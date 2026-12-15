"""Stage a private city camera variant from the pinned game package.

Keep the trained detection network, local projection, tracker and policy window.
Extend the number of independent state slots. Never send labels or map/road IDs.
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys
HERE=Path(__file__).resolve().parent
CITY=HERE.parent
ROOT=CITY.parents[1]
SIGHT=CITY.parent/'sight'/'src'
STAGE=ROOT/'build/regional/city/optics'
SEALED=ROOT/'build/regional/sight/sealed'

def one(s,needle,value):
    if s.count(needle)!=1:raise ValueError('Template mismatch '+needle[:60])
    return s.replace(needle,value)

def read(stem):
    return (SIGHT/(stem+'.cs')).read_text(encoding='utf8').replace('namespace TidalSight','namespace TidalCity')

def pipe():
    s=read('OpticalPipe')
    s=one(s,'new bool[5]','new bool[80]')
    s=one(s,'new Preview[5]','new Preview[80]')
    s=one(s,'new[]{"TIDAL_SIGHT"','new[]{"TIDAL_CITY","TIDAL_SIGHT"')
    # One-way diagnostic channel. Replay the exact network proposals for
    # alternative image trackers without rerendering or revealing any truth.
    s=one(s,'internal float[] Rects;', 'internal float[] Rects;internal byte[] Features;')
    s=one(s,'private readonly StreamWriter log;', 'private readonly StreamWriter log;private readonly BinaryWriter features;')
    s=one(s,'log=new StreamWriter(Host.FileAt("optical.csv"),false);','''features=new BinaryWriter(new BufferedStream(File.Create(Host.FileAt("features.bin")),65536));
            log=new StreamWriter(Host.FileAt("optical.csv"),false);''')
    s=one(s,'CheckMagic(input,"OBS3");','CheckMagic(input,"OBS4");')
    s=one(s,'return new Preview{Round=job.Round,','''int m=input.ReadInt32();
            if(m<0||m>4096)throw new Exception("Proposal limit");
            byte[] feats=input.ReadBytes(40*m);
            if(feats.Length!=40*m)throw new EndOfStreamException("Short feature packet");
            return new Preview{Features=feats,Round=job.Round,''')
    s=one(s,'log.Write(job.Round+', '''features.Write(job.Round);features.Write(job.Site);features.Write(job.Index);
                            features.Write(job.Stamp);features.Write(packet.Features.Length/40);features.Write(packet.Features);
                            log.Write(job.Round+''')
    s=one(s,'lock(journal){log.Dispose();}', 'lock(journal){log.Dispose();features.Close();}')
    s=one(s,'            internal byte[] Rgb;','            internal byte[] Rgb; internal long Queued;')
    s=one(s,'Rgb=rgb','Rgb=rgb,Queued=Stopwatch.GetTimestamp()')
    s=one(s,'model_ms,wall_ms,boxes','model_ms,wall_ms,boxes,complete_tick,queue_ms,total_ms')
    s=one(s,'timer.Stop();','''timer.Stop();
                        long received=Stopwatch.GetTimestamp();
                        int at=Host.Clock;
                        double total=(received-job.Queued)*1000d/Stopwatch.Frequency;''')
    s=one(s,'+packet.Rects.Length/5);','''+packet.Rects.Length/5+","+at+","+
                                Math.Max(0,total-timer.Elapsed.TotalMilliseconds).ToString("F4",Host.Inv)+","+total.ToString("F4",Host.Inv));''')
    s=one(s,'var worker=child;', '''var worker=child;
                Host.Log("Worker process="+worker.Id+" isolated camera input");''')
    s=one(s,'if(!child.WaitForExit(2500)&&!child.HasExited)child.Kill();','''if(!child.WaitForExit(2500)&&!child.HasExited)child.Kill();
                        Host.Log("Worker CPU ms="+child.TotalProcessorTime.TotalMilliseconds.ToString("F1",Host.Inv));''')
    return s

def lens():
    s=read('MedianView').split('    internal static class Profile')[0]
    s=one(s,'lens.farClipPlane=550;', 'lens.farClipPlane=CityEyes.LensRange;')
    start=s.index('        // Lateral rail')
    end=s.index('        private double Now()')
    s=s[:start]+'''        private Pose placement;
        private long start;
        internal void Aim(Pose p,int origin){
            if(Problem!=null)throw new Exception(Problem);
            lens.enabled=false;
            if(stopped||p==null)return;
            placement=p;epoch=origin;round=p.block;site=p.slot;index=p.index;offset=0;
            last=-100;
            transform.position=p.anchor+OpticalPipe.Mount*p.up;
            transform.rotation=Quaternion.LookRotation(p.forward,p.up)*Quaternion.Euler(OpticalPipe.Pitch,0,0);
            lens.enabled=true;
        }
'''+s[end:]
    s=one(s,'tick=Now();','start=System.Diagnostics.Stopwatch.GetTimestamp();tick=Now();')
    s=one(s,'private Pose placement;', 'private Pose placement; internal Pack batch;')
    s=one(s,'                pixels.ReadPixels(','''                if(batch!=null){
                    if(Now()!=tick)throw new Exception("Batched exposure clock mismatch");
                    batch.Add(color,placement,tick,start);return;
                }
                pixels.ReadPixels(''')
    s=one(s,'if(link.Offer(round,site,index,tick,offset,data)){','''double render=(System.Diagnostics.Stopwatch.GetTimestamp()-start)*1000d/System.Diagnostics.Stopwatch.Frequency;
                bool accepted=link.Offer(round,site,index,tick,offset,data);
                CityEyes.Exposed(placement,tick,render,data,accepted);
                if(accepted){
#if CITY_DEPTH
                    LensProof.Accepted(placement,lens,tick,data,rt,color,meter,(a,b)=>light(a,b));
                    if(Now()!=tick)throw new Exception("Reference frame changed during label pass");
#endif
                    placement.index++;
                    placement.latest=tick;''')
    return s+'}\n'

def main(tracker='Original'):
    profile=json.loads((SEALED/'profile.json').read_text())
    camera=STAGE/'camera'
    camera.mkdir(parents=True,exist_ok=True)
    for rel,sha in profile['files'].items():
        if not (rel.startswith('camera/') or rel=='engine/python.exe'):continue
        path=SEALED/rel
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:raise ValueError(rel)
        if rel.startswith('camera/'):shutil.copyfile(path,camera/path.name)
    worker=camera/'worker.py'
    s=one(worker.read_text(encoding='utf8'),'if site>=5:', 'if site>=80:')
    s=one(s,'TRIAL_LIMIT=8.75','TRIAL_LIMIT=9.0')
    s=one(s,"REPLY.pack(b'OBS3'", "REPLY.pack(b'OBS4'")
    s=one(s,'        sink.flush()', '''        sink.write(struct.pack("<I",len(det)))
        sink.write(np.ascontiguousarray(det,dtype="<f").tobytes())
        sink.flush()''')
    if tracker in ('Median','Persistent'):
        method=(HERE/'median.py').read_text(encoding='utf8')
        s=one(s,'from tracking import Monitor,Settings', 'from tracking import Monitor,Settings,Track\n'+method+'\nTrack.sign=property(median_sign)')
    elif tracker!='Original':raise ValueError('Unknown counter')
    if tracker=='Persistent':
        occupancy=(HERE/'occupied.py').read_text(encoding='utf8')
        s=one(s,'class Station:',occupancy+'\n\nclass Station:')
        s=one(s,'self.track=Monitor(settings)','self.track=QueueMonitor(settings)')
    quality=(Path(__file__).parent/'texture.py').read_text(encoding='utf8')
    s=one(s,'class Station:',quality+'\n\nclass Station:')
    s=one(s,'        sample=rgb[::12,::12]\n        usable=bool(np.std(sample)>=5.0 and 3.0<sample.mean()<252.)',
          '        usable=scene_ok(rgb)')
    s=s.replace('# Dedicated road only. Physical lane centres are at ±2.5 and ±7.5 m.',
                '# Local 2+2 medium roads. Surveyed outer lane centres are at roughly ±7.5 m.')
    worker.write_text(s,encoding='utf8',newline='\n')
    if {p.name for p in camera.iterdir()}!={Path(rel).name for rel in profile['files'] if rel.startswith('camera/')}:
        raise ValueError('Unexpected worker file')
    w=read('OpticalPolicy').split('    internal struct Advice')[0]+'}\n'
    for name,source in [('MedianView',lens()),('OpticalPipe',pipe()),('CounterWindow',w)]:
        (STAGE/(name+'.cs')).write_text(source,encoding='utf8',newline='\n')
    print('Prepared multi-site sensor from pinned model',profile['model'])

if __name__=='__main__':
    args=sys.argv[1:]
    if args and args[-1]=='--check':
        args.pop()
        STAGE=STAGE.parent/'check-Camera'/'optics'
    main(*args)
