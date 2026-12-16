using System;
using System.IO;
using System.Threading;
using System.Diagnostics;
using System.Collections.Generic;

namespace TidalCity {
    // One reader, a bounded pool and no Unity calls on the worker thread.
    // The child decodes the one verified silent clip. Closing the reader
    // cannot terminate a game, player, or an encoder from another session.
    internal sealed class SceneReader : IDisposable {
        internal const int W=1600,H=900;
        private const int Capacity=4;
        private readonly Queue<byte[]> pool=new Queue<byte[]>(),full=new Queue<byte[]>();
        private readonly object sync=new object();
        private readonly Thread reader;
        private readonly Process child;
        private readonly int count;
        private bool quit,done;
        private string error;
        internal SceneReader(string exe,string path,int n,int startFrame,int rate){
            count=n-startFrame;
            if(count<1||startFrame<0||rate<1||!File.Exists(exe)||!File.Exists(path)||path.IndexOf('"')>=0)
                throw new IOException("Missing recording");
            for(int i=0;i<Capacity;i++)pool.Enqueue(new byte[W*H*3]);
            string seek=startFrame>0?" -ss "+((double)startFrame/rate).ToString("F8",System.Globalization.CultureInfo.InvariantCulture):"";
            string args="-nostdin -hide_banner -loglevel error -threads 2"+seek+" -i \""+path+
                "\" -map 0:v:0 -an -sn -dn -filter_threads 1 -vf vflip -pix_fmt rgb24 -f rawvideo pipe:1";
            var start=new ProcessStartInfo(exe,args);
            start.CreateNoWindow=true;start.WindowStyle=ProcessWindowStyle.Hidden;
            start.UseShellExecute=false;start.RedirectStandardOutput=true;
            child=new Process();child.StartInfo=start;
            if(!child.Start())throw new IOException("Cannot start decoder");
            reader=new Thread(Read);
            reader.IsBackground=true;
            reader.Start();
        }
        private void Read(){
            try{
                Stream input=child.StandardOutput.BaseStream;
                for(int frame=0;frame<count;frame++){
                    byte[] bytes;
                    lock(sync){
                        while(!quit&&pool.Count==0)Monitor.Wait(sync);
                        if(quit)return;
                        bytes=pool.Dequeue();
                    }
                    for(int used=0;used<bytes.Length;){
                        int got=input.Read(bytes,used,bytes.Length-used);
                        if(got<1)throw new IOException("Short recording "+frame);
                        used+=got;
                    }
                    lock(sync){
                        if(quit)return;
                        full.Enqueue(bytes);
                    }
                }
                if(input.ReadByte()!=-1)throw new IOException("Extra decoded data");
                if(!child.WaitForExit(5000)||child.ExitCode!=0)throw new IOException("Decoder failed");
                lock(sync)done=true;
            }catch(Exception e){lock(sync)if(!quit)error=e.Message;}
        }
        internal byte[] Next(out bool finished){
            lock(sync){
                if(error!=null)throw new IOException(error);
                finished=done&&full.Count==0;
                return full.Count==0?null:full.Dequeue();
            }
        }
        internal void Release(byte[] b){
            lock(sync){pool.Enqueue(b);Monitor.PulseAll(sync);}
        }
        public void Dispose(){
            lock(sync){
                if(quit)return;
                quit=true;Monitor.PulseAll(sync);
            }
            try{if(!child.HasExited)child.Kill();}catch(InvalidOperationException){}
            if(reader!=null&&reader.IsAlive)reader.Join(1500);
            child.Dispose();
            lock(sync){pool.Clear();full.Clear();}
        }
    }
}
