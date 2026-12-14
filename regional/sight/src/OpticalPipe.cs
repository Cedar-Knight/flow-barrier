using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;
using Process=System.Diagnostics.Process;
using ProcessStartInfo=System.Diagnostics.ProcessStartInfo;
using ProcessWindowStyle=System.Diagnostics.ProcessWindowStyle;
using Stopwatch=System.Diagnostics.Stopwatch;

namespace TidalSight {
    internal sealed class Preview {
        internal int Round,Site,Index;
        internal float Offset;
        internal CounterWindow Total;
        internal byte[] Rgb;
        internal float[] Rects;
    }

    // Each camera stays with one child. Its input is only complete packets. No
    // shared game memory, network port, output folder or screenshot input.
    internal sealed class OpticalPipe : IDisposable {
        internal const int Width=640,Height=360;
        internal const float Pitch=24f,Fov=45f,Mount=9f;
        private sealed class Job {
            internal int Round,Site,Index;
            internal double Stamp;
            internal float Offset;
            internal byte[] Rgb;
        }
        private readonly Queue<Job>[] pending;
        private readonly StreamWriter log;
        private readonly object journal=new object();
        private int started;
        private readonly bool[] waiting=new bool[5];
        private readonly Preview[] latest=new Preview[5];
        private readonly Thread[] threads;
        private readonly object gate=new object();
        private readonly bool record;
        private volatile bool stop;
        private volatile string error;
        private volatile bool ready;
        private readonly Process[] children;
        private readonly string exe,script,model,arguments;
        internal string Error{get{return error;}}
        internal bool Ready{get{return ready;}}
        private static string PathVar(string name){
            string path=Environment.GetEnvironmentVariable(name);
            if(string.IsNullOrEmpty(path)||!Path.IsPathRooted(path)||!File.Exists(path)||path.IndexOf('"')>=0)
                throw new Exception("Optics launcher path "+name);
            return Path.GetFullPath(path);
        }
        internal OpticalPipe(){
            exe=PathVar("TIDAL_OPTICAL_HOST");
            script=PathVar("TIDAL_OPTICAL_SCRIPT");
            model=PathVar("TIDAL_OPTICAL_ONNX");
            if(Path.GetFileName(script)!="worker.py"||Path.GetFileName(model)!="lens.onnx"||
               !Path.GetFileName(exe).Equals("python.exe",StringComparison.OrdinalIgnoreCase))
                throw new Exception("Unexpected camera worker");
            string[] settings=File.ReadAllLines(Host.FileAt("lens.txt"));
            float hi,lo;int workers;
            if(settings.Length!=3||!int.TryParse(settings[0],out workers)||workers<1||workers>8||
               !float.TryParse(settings[1],System.Globalization.NumberStyles.Float,Host.Inv,out hi)||
               !float.TryParse(settings[2],System.Globalization.NumberStyles.Float,Host.Inv,out lo)||
               !(hi>lo&&lo>=.045f&&hi<1))throw new Exception("Invalid optical settings");
            arguments="-I -B -u \""+script+"\" --model \""+model+"\" --threads "+workers+
                " --high "+hi.ToString("R",Host.Inv)+" --low "+lo.ToString("R",Host.Inv);
            string backend=Host.FileAt("device.txt");
            string device=File.Exists(backend)?File.ReadAllText(backend).Trim():"cpu";
            if(device!="cpu"&&device!="auto"&&device!="npu")throw new Exception("Camera processor");
            arguments+=" --device "+device;
            record=File.Exists(Host.FileAt("sensor-audit.txt"));
            int count=1;
            string pools=Host.FileAt("workers.txt");
            if(File.Exists(pools)&&(!int.TryParse(File.ReadAllText(pools).Trim(),out count)||count<1||count>5))
                throw new Exception("Worker count");
            pending=new Queue<Job>[count];
            threads=new Thread[count];children=new Process[count];
            log=new StreamWriter(Host.FileAt("optical.csv"),false);
            log.WriteLine("round,site,frame,t,offset,span,valid,gap,pairs_f,in_f,out_f,stock_f,stopped_f,speed_f,quality_f,pairs_b,in_b,out_b,stock_b,stopped_b,speed_b,quality_b,model_ms,wall_ms,boxes");
            for(int i=0;i<count;i++){
                int channel=i;
                pending[i]=new Queue<Job>();
                threads[i]=new Thread(delegate(){Loop(channel);});
                threads[i].Name="Tidal local RGB pipe "+i;
                threads[i].IsBackground=true;
            }
            foreach(var task in threads)task.Start();
        }
        internal bool Available(int site){
            lock(gate){return !stop&&ready&&error==null&&!waiting[site];}
        }
        internal bool Offer(int round,int site,int index,double tick,float offset,byte[] rgb){
            if(rgb.Length!=Width*Height*3)throw new Exception("RGB packet length");
            lock(gate){
                if(stop||!ready||error!=null||waiting[site])return false;
                waiting[site]=true;
                pending[site%pending.Length].Enqueue(new Job{Round=round,Site=site,Index=index,Stamp=tick,Offset=offset,Rgb=rgb});
                Monitor.PulseAll(gate);
                return true;
            }
        }
        internal Preview Image(int round,int site){
            lock(gate){var p=latest[site];return p!=null&&p.Round==round?p:null;}
        }
        internal CounterWindow Totals(int round,int site){
            var p=Image(round,site);return p==null?null:p.Total;
        }
        private static void CheckMagic(BinaryReader source,string tag){
            for(int i=0;i<tag.Length;i++)if(source.ReadByte()!=(byte)tag[i])throw new Exception("Optical reply "+tag);
        }
        private static void Send(BinaryWriter output,Job job){
            output.Write(0x334D4143); // CAM3 + camera address
            output.Write(job.Site);
            output.Write(0x314D4143); // identical CAM1 packet for offline replay
            output.Write(job.Index);
            output.Write(job.Stamp);
            output.Write(Mount);output.Write(Pitch);output.Write(Fov);output.Write(job.Offset);
            output.Write(job.Rgb);output.Flush();
        }
        private static Preview Receive(BinaryReader input,Job job){
            CheckMagic(input,"OBS3");
            if(input.ReadInt32()!=job.Index)throw new Exception("Out of order camera reply");
            float[] values=new float[18];
            for(int i=0;i<values.Length;i++)values[i]=input.ReadSingle();
            int n=input.ReadInt32();
            if(n<0||n>20)throw new Exception("Too many boxes");
            var rects=new float[n*5];
            for(int i=0;i<rects.Length;i++){
                float value=input.ReadSingle();
                if(!(value>=0&&value<=640))throw new Exception("Invalid box");
                rects[i]=value;
            }
            return new Preview{Round=job.Round,Site=job.Site,Index=job.Index,Offset=job.Offset,
                 Total=new CounterWindow(job.Stamp,values),Rgb=job.Rgb,Rects=rects};
        }
        private void Loop(int channel){
            var queue=pending[channel];
            Process child=null;
            var raws=new Dictionary<string,Stream>();
            try{
                var info=new ProcessStartInfo(exe,arguments);
                info.UseShellExecute=false;
                info.RedirectStandardInput=true;info.RedirectStandardOutput=true;
                info.RedirectStandardError=true;info.CreateNoWindow=true;info.WindowStyle=ProcessWindowStyle.Hidden;
                info.WorkingDirectory=Path.GetDirectoryName(script);
                foreach(string key in new[]{"TIDAL_SIGHT","TIDAL_OPTICAL_HOST","TIDAL_OPTICAL_SCRIPT","TIDAL_OPTICAL_ONNX"})
                    info.EnvironmentVariables.Remove(key);
                info.EnvironmentVariables["OMP_NUM_THREADS"]="1";
                info.EnvironmentVariables["OPENBLAS_NUM_THREADS"]="1";
                child=new Process();children[channel]=child;child.StartInfo=info;
                if(!child.Start())throw new Exception("Could not start local camera worker");
                var worker=child;
                var errors=new Thread(delegate(){
                    try{
                        string m;
                        while((m=worker.StandardError.ReadLine())!=null)
                            Host.Log("Optical worker "+m.Substring(0,Math.Min(m.Length,512)));
                    }catch(Exception){}
                });
                errors.IsBackground=true;errors.Start();
                using(var w=new BinaryWriter(worker.StandardInput.BaseStream))
                using(var r=new BinaryReader(worker.StandardOutput.BaseStream)){
                    CheckMagic(r,"TDL3");
                    Host.Log("RGB worker ready, process "+worker.Id+" channel "+channel);
                    if(Interlocked.Increment(ref started)==threads.Length)ready=true;
                    while(!stop){
                        Job job;
                        lock(gate){
                            while(!stop&&queue.Count==0)Monitor.Wait(gate,1000);
                            if(stop)break;
                            job=queue.Dequeue();
                        }
                        var timer=Stopwatch.StartNew();
                        Send(w,job);
                        var packet=Receive(r,job);
                        timer.Stop();
                        lock(gate){latest[job.Site]=packet;waiting[job.Site]=false;}
                        lock(journal){
                            log.Write(job.Round+","+job.Site+","+job.Index+","+job.Stamp.ToString("R",Host.Inv)+","+job.Offset.ToString("R",Host.Inv));
                            foreach(float f in packet.Total.Values)log.Write(","+f.ToString("R",Host.Inv));
                            log.WriteLine(","+timer.Elapsed.TotalMilliseconds.ToString("F4",Host.Inv)+","+packet.Rects.Length/5);
                            if(job.Index%32==0)log.Flush();
                        }
                        if(record){
                            string id="camera-"+job.Round+"-"+job.Site+".raw";
                            Stream stream;
                            if(!raws.TryGetValue(id,out stream)){
                                stream=new FileStream(Host.FileAt(id),FileMode.CreateNew,FileAccess.Write,FileShare.Read,1048576);
                                raws[id]=stream;
                            }
                            stream.Write(job.Rgb,0,job.Rgb.Length);
                        }
                    }
                    w.Write(0x54495551);w.Flush();
                }
            }catch(Exception e){
                if(!stop){error="Camera worker stopped. "+e.Message;Host.Log("Optics fault "+e);}
            }finally{
                ready=false;
                foreach(var raw in raws.Values)raw.Dispose();
                if(child!=null){
                    try{
                        if(!child.WaitForExit(2500)&&!child.HasExited)child.Kill();
                        child.Close();
                    }catch(Exception){}
                }
            }
        }
        public void Dispose(){
            lock(gate){stop=true;Monitor.PulseAll(gate);}
            bool done=true;
            for(int i=0;i<threads.Length;i++){
                if(threads[i].Join(4000))continue;
                var child=children[i];
                try{if(child!=null&&!child.HasExited)child.Kill();}catch(Exception){}
                done=threads[i].Join(2000)&&done;
            }
            if(done)lock(journal){log.Dispose();}
            else Host.Log("Optics fault while shutting down camera child");
        }
    }
}
