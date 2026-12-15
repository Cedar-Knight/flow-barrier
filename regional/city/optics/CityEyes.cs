using System;
using System.IO;
using System.Collections.Generic;
using System.Globalization;
using ColossalFramework;
using UnityEngine;

namespace TidalCity {
    internal sealed class Pose {
        internal readonly int slot,segment;
        internal readonly Vector3 anchor,forward,up;
        internal double latest=-100;
        internal int block,index;
        private static float Parse(string s){return float.Parse(s,CultureInfo.InvariantCulture);}
        internal Pose(int id,string line){
            slot=id;
            var row=line.Split(',');
            segment=int.Parse(row[1]);
            anchor=new Vector3(Parse(row[2]),Parse(row[3]),Parse(row[4]));
            forward=new Vector3(Parse(row[5]),Parse(row[6]),Parse(row[7])).normalized;
            up=Vector3.Cross(forward,Vector3.Cross(Vector3.up,forward)).normalized;
            if(forward.sqrMagnitude<.99f||up.sqrMagnitude<.99f)throw new Exception("Bad site");
        }
    }
    // Reuse a small pool of offscreen render targets. One outstanding frame per
    // station. A skipped slot is never backfilled with stale or duplicated imagery.
    internal sealed class CityEyes : IDisposable {
        readonly Pose[] stations;
        readonly MedianView[] lenses;
        readonly OpticalPipe pipe;
        readonly Pack batch;
        readonly int[] budget;
        readonly int width;
        readonly int period;
        readonly int rate,previous;
        readonly StreamWriter polls,engine;
        static StreamWriter exposures;
        internal static int LensRange{get;private set;}
        int next,prior=-1,block=0,inspected=-1,frames;
        bool closed;
        public CityEyes(){
            LensRange=int.Parse(File.ReadAllText(Host.FileAt("range.txt")).Trim());
            if(LensRange<60||LensRange>550)throw new Exception("Lens range");
            Host.Log("Station far clip m="+LensRange);
            string[] rows=File.ReadAllLines(Host.FileAt("poses.csv"));
            string[] cfg=File.ReadAllLines(Host.FileAt("optics.txt"));
            stations=new Pose[rows.Length-1];
            for(int i=0;i<stations.Length;i++){
                var v=stations[i]=new Pose(i,rows[i+1]);
                var seg=Singleton<NetManager>.instance.m_segments.m_buffer[v.segment];
                if((seg.m_flags&NetSegment.Flags.Created)==0||Vector3.Distance(seg.m_middlePosition,v.anchor)>130f)
                    throw new Exception("Wrong mount: "+v.segment);
            }
            budget=Array.ConvertAll(cfg[0].Split(','),delegate(string s){return int.Parse(s);});
            width=int.Parse(cfg[1]);
            period=int.Parse(cfg[3]);
            rate=int.Parse(File.ReadAllText(Host.FileAt("capture.txt")));
            previous=Time.captureFramerate;
            foreach(int b in budget)if(b<1||b>stations.Length||b>80)throw new Exception("Invalid site budget");
            int readers=int.Parse(cfg[2]);
            if(readers<1||readers>8||width<256||period<3||period>16)throw new Exception("Invalid optics interval");
            var rig=ToolsModifierControl.cameraController;
            if(rig==null||rig.m_camera==null)throw new Exception("No main camera");
            rig.m_freeCamera=true;
            rig.m_unlimitedCamera=true;
            rig.DisableFocusEffects();
            // The game submits its road meshes relative to the main camera.
            // Centre the render area on the surveyed ground extents, including
            // the far detection line of each station. No dynamic traffic input.
            var bounds=new Bounds(stations[0].anchor,Vector3.zero);
            foreach(var p in stations){bounds.Encapsulate(p.anchor);bounds.Encapsulate(p.anchor+p.forward*55f);}
            float distance=float.Parse(cfg[4],Host.Inv);
            rig.SetOverrideModeOn(bounds.center,new Vector2(0,82),distance);
            Host.Log("Camera extent "+bounds+" distance="+distance);
            polls=new StreamWriter(Host.FileAt("fresh.csv"));
            polls.WriteLine("block,budget,tick,site,index,sample_t,age,span,valid,gap,usable");
            engine=new StreamWriter(Host.FileAt("renders.csv"));
            engine.WriteLine("block,budget,tick,unity,rt,ready,scheduled");
            exposures=new StreamWriter(Host.FileAt("exposures.csv"));
            exposures.WriteLine("block,site,index,t,game_tick,unity,render_ms,accepted,mean,sd");
            pipe=new OpticalPipe();
            if(File.Exists(Host.FileAt("batch.txt")))batch=new Pack(pipe,readers);
            lenses=new MedianView[readers];
            for(int i=0;i<readers;i++){
                var go=new GameObject("Tidal local survey camera "+i);
                var v=lenses[i]=go.AddComponent<MedianView>();
                v.Setup(rig.m_camera,pipe,i);
                v.batch=batch;
            }
            Host.Log("GPU "+SystemInfo.graphicsDeviceName+" optical pool="+readers);
        }
        private void Poll(int current,int count){
            if(inspected>=current/8)return;
            inspected=current/8;
            for(int i=0;i<count;i++){
                var image=pipe.Image(block,i);
                var v=image==null?null:image.Total;
                string metrics=v==null?"-1,-1,-1,0,0,0,0":image.Index+","+v.At.ToString("R",Host.Inv)+","+
                    (current-v.At).ToString("F3",Host.Inv)+","+v.Values[0].ToString("R",Host.Inv)+","+v.Values[1].ToString("R",Host.Inv)+","+
                    v.Values[2].ToString("R",Host.Inv)+","+(v.Valid(current)?1:0);
                polls.WriteLine(block+","+count+","+current+","+i+","+metrics);
            }
        }
        internal void Frame(){
            if(closed)return;
            if(pipe.Error!=null)throw new Exception(pipe.Error);
            foreach(var lens in lenses)lens.Aim(null,0);
            int tick=Host.Clock;
            if(tick<0||tick==prior&&rate==0||tick>=width*budget.Length)return;
            prior=tick;
            var sm=Singleton<SimulationManager>.instance;
            int origin=Host.FirstGameFrame;
            int b=tick/width+1;
            int count=budget[b-1];
            if(block!=b){
                Host.ConfirmAudio("camera block "+b);
                if(rate>0)Time.captureFramerate=rate;
                Host.Log("CAM block="+b+" tick="+tick+" budget="+count+" ready="+pipe.Ready+" capture="+Time.captureFramerate);
                block=b;next=0;
                foreach(var p in stations){p.index=0;p.block=b;p.latest=-100;}
            }
            Poll(tick,count);
            double at=(long)sm.m_referenceFrameIndex-origin+(double)sm.m_referenceTimer;
            int actors=0,pending=0;
            if(pipe.Ready&&at>=(b-1)*width){
                for(int n=0;n<count&&actors<lenses.Length;n++){
                    int i=next;
                    next=(next+1)%count;
                    if(!pipe.Available(i)){pending++;continue;}
                    Pose p=stations[i];
                    if(at-p.latest<period-.15)continue;
                    lenses[actors++].Aim(p,origin);
                }
            }
            if(batch!=null)batch.Begin(actors);
            engine.WriteLine(b+","+count+","+tick+","+Time.frameCount+","+Time.realtimeSinceStartup.ToString("R",Host.Inv)+","+
                             (pipe.Ready?1:0)+","+actors);
            if(++frames%128==0){engine.Flush();polls.Flush();exposures.Flush();}
        }
        internal static void Exposed(Pose p,double tick,double ms,byte[] rgb,bool accepted){
            if(exposures==null)return;
            double sum=0,squared=0;int pixels=0;
            for(int j=0;j<rgb.Length;j+=113){int v=rgb[j];sum+=v;squared+=v*v;pixels++;}
            double mean=sum/pixels,std=Math.Sqrt(Math.Max(0,squared/pixels-mean*mean));
            exposures.WriteLine(p.block+","+p.slot+","+p.index+","+tick.ToString("R",Host.Inv)+","+Host.Clock+","+Time.frameCount+","+
                                ms.ToString("F4",Host.Inv)+","+(accepted?1:0)+","+mean.ToString("F2",Host.Inv)+","+std.ToString("F2",Host.Inv));
            // A sparse proof sample. No screen or ground-truth input to the worker.
            if(accepted&&(p.index==1||p.index==19))
                File.WriteAllBytes(Host.FileAt("site-"+p.block+"-"+p.slot+"-"+p.index+".rgb"),rgb);
        }
        public void Dispose(){
            if(closed)return;
            closed=true;
            if(rate>0)Time.captureFramerate=previous;
#if CITY_DEPTH
            LensProof.Finish();
#endif
            foreach(var v in lenses)if(v!=null)v.Close();
            if(batch!=null)batch.Dispose();
            pipe.Dispose();
            polls.Dispose();engine.Dispose();exposures.Dispose();exposures=null;
        }
    }
}
