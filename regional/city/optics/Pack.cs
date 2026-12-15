using System;
using System.IO;
using UnityEngine;
using Clock=System.Diagnostics.Stopwatch;

namespace TidalCity {
    // Stack tone-mapped views on the GPU, then read one strip of pixels.
    // A slot carries the pose and image time from the originating camera.
    internal sealed class Pack : IDisposable {
        const int W=OpticalPipe.Width,H=OpticalPipe.Height,Bytes=W*H*3;
        private struct Slot {
            public Pose p;
            public int index;
            public long begin;
            public double stamp;
        }
        readonly OpticalPipe pipe;
        readonly Slot[] slots;
        readonly RenderTexture[] strips;
        readonly Texture2D[] targets;
        readonly Texture2D calibration;
        readonly byte[][] direct;
        readonly int[] order;
        private RenderTexture combined;
        readonly StreamWriter timings;
        private int total,received,frame;
        private long start;
        internal Pack(OpticalPipe pipe,int capacity){
            if((SystemInfo.copyTextureSupport&UnityEngine.Rendering.CopyTextureSupport.Basic)==0)
                throw new Exception("No texture region copies");
            this.pipe=pipe;
            slots=new Slot[capacity];
            targets=new Texture2D[capacity];
            strips=new RenderTexture[capacity];
            calibration=new Texture2D(W,H,TextureFormat.RGB24,false);
            direct=new byte[capacity][];
            order=new int[capacity];
            timings=new StreamWriter(Host.FileAt("batches.csv"));
            timings.WriteLine("unity,tick,images,submit_ms,read_ms,dispatch_ms,tested,order");
        }
        internal void Begin(int n){
            // No frame can silently consume a previous frame's imagery.
            if(received!=total||n<0||n>slots.Length)throw new Exception("Incomplete batch");
            frame=Time.frameCount;received=0;total=n;
            if(n==0)return;
            combined=strips[n-1];
            if(combined==null){
                combined=strips[n-1]=new RenderTexture(W,H*n,0,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB);
                combined.antiAliasing=1;
                if(!combined.Create())throw new Exception("No texture strip");
            }
        }
        private static bool Matches(byte[] strip,int row,byte[] truth){
            int off=row*Bytes;
            for(int i=0;i<Bytes;i++)if(strip[off+i]!=truth[i])return false;
            return true;
        }
        internal void Add(RenderTexture source,Pose p,double stamp,long begin){
            if(Time.frameCount!=frame||received>=total)throw new Exception("Stale batch");
            if(received==0)start=begin;
            bool test=order[total-1]==0;
            if(test){
                RenderTexture.active=source;
                calibration.ReadPixels(new Rect(0,0,W,H),0,0,false);
                direct[received]=calibration.GetRawTextureData();
            }
            combined.MarkRestoreExpected();
            Graphics.CopyTexture(source,0,0,0,0,W,H,combined,0,0,0,H*received);
            slots[received++]=new Slot{p=p,index=p.index,stamp=stamp,begin=begin};
            if(received<total)return;
            long ready=Clock.GetTimestamp();
            RenderTexture.active=combined;
            var target=targets[total-1];
            if(target==null)target=targets[total-1]=new Texture2D(W,H*total,TextureFormat.RGB24,false);
            target.ReadPixels(new Rect(0,0,W,H*total),0,0,false);
            var raw=target.GetRawTextureData();
            if(raw.Length!=total*Bytes)throw new Exception("Strip dimensions");
            long end=Clock.GetTimestamp();
            double f=1000d/Clock.Frequency;
            if(test){
                bool normal=true,reverse=true;
                for(int k=0;k<total;k++){
                    normal&=Matches(raw,k,direct[k]);
                    reverse&=Matches(raw,total-1-k,direct[k]);
                    direct[k]=null;
                }
                if(!normal&&!reverse)throw new Exception("Batched and direct pixels differ");
                if(normal&&reverse&&total>1)throw new Exception("Indistinguishable calibration views");
                order[total-1]=normal?1:-1;
                Host.Log("CPU/GPU pixel check n="+total+" order="+order[total-1]+" byte-identical");
            }
            for(int k=0;k<total;k++){
                var s=slots[k];
                var pose=s.p;
                if(pose.index!=s.index||Math.Abs(stamp-s.stamp)>.001)throw new Exception("Batch pose clock");
                var rgb=new byte[Bytes];
                int row=order[total-1]<0?total-1-k:k;
                Buffer.BlockCopy(raw,row*Bytes,rgb,0,Bytes);
                bool taken=pipe.Offer(pose.block,pose.slot,pose.index,s.stamp,0,rgb);
                CityEyes.Exposed(pose,s.stamp,(end-s.begin)*f,rgb,taken);
                if(taken){pose.index++;pose.latest=s.stamp;}
            }
            timings.WriteLine(frame+","+Host.Clock+","+total+","+((ready-start)*f).ToString("F4",Host.Inv)+","+
                              ((end-ready)*f).ToString("F4",Host.Inv)+","+((Clock.GetTimestamp()-end)*f).ToString("F4",Host.Inv)+","+
                              (test?1:0)+","+order[total-1]);
        }
        public void Dispose(){
            timings.Dispose();
            foreach(var v in targets)if(v!=null)UnityEngine.Object.Destroy(v);
            foreach(var v in strips)if(v!=null){v.Release();UnityEngine.Object.Destroy(v);}
            UnityEngine.Object.Destroy(calibration);
        }
    }
}
