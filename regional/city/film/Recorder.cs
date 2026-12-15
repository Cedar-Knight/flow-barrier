using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using ColossalFramework;
using UnityEngine;
using Process=System.Diagnostics.Process;
using ProcessStartInfo=System.Diagnostics.ProcessStartInfo;
using ProcessWindowStyle=System.Diagnostics.ProcessWindowStyle;

namespace TidalCity {
    public sealed partial class Host {
        // One-way export. Presentation reads a copy of completed guard
        // actions, never calls into the guard or assigns vehicles to lanes.
        private struct Cue {
            internal int at,state;
            internal string action;
            internal bool returning;
        }
        private static readonly Queue<Cue> captions=new Queue<Cue>();
        private struct Snapshot { internal int at,bodies,units,unresolved; }
        private static readonly Queue<Snapshot> scans=new Queue<Snapshot>();
        private Snapshot lastScan;
        internal static void Observations(int tick,int bodies,int units,int unresolved){
            lock(scans)scans.Enqueue(new Snapshot{at=tick,bodies=bodies,units=units,unresolved=unresolved});
        }
        internal static void Caption(int at,string action,int state,bool returning){
            lock(captions)captions.Enqueue(new Cue{at=at,action=action,state=state,returning=returning});
        }
        private Cue cue;
        private int signalReturn;
        private string displayed;
        private LiveHud live;
        private int originalRate,filmRate,images,w,h,prepared;
        private double recordedTime=-1,aimed;
        private string error;
        private Process encoder;
        private Stream feed;
        private StreamWriter frames;
#if CITY_RAIL
        private StreamWriter targets;
        internal static volatile int PublishedTick=-1;
        private double referenceTime;
        private int completed;
#endif
        private Texture2D pixels;

        partial void PrepareReplay(){
            if(Current==null||Mode!="Street")throw new Exception("Capture is only available for a live street");
            var opts=File.ReadAllLines(FileAt("film.txt"));
            filmRate=int.Parse(opts[0]);
            originalRate=Time.captureFramerate;
            var cam=ToolsModifierControl.cameraController;
            cam.m_unlimitedCamera=true;
            cam.DisableFocusEffects();
            live=new LiveHud(Current);
            cue=new Cue{action="BASE"};
            w=Screen.width;h=Screen.height;
            if(w!=1600||h!=900)throw new Exception("Unexpected capture size "+w+"x"+h);
            var args="-n -v error -hide_banner -f rawvideo -pixel_format rgb24 -video_size "+w+"x"+h+
                " -framerate "+filmRate+" -i pipe:0 -vf vflip -an -c:v libx264 -threads 3 -preset veryfast -crf 16"+
                " -pix_fmt yuv420p -movflags +faststart \""+FileAt("street.mp4")+"\"";
            var si=new ProcessStartInfo(opts[1],args);
            si.UseShellExecute=false;si.CreateNoWindow=true;si.WindowStyle=ProcessWindowStyle.Hidden;
            si.RedirectStandardInput=true;si.RedirectStandardError=true;
            encoder=new Process();encoder.StartInfo=si;
            if(!encoder.Start())throw new Exception("No video encoder");
            feed=encoder.StandardInput.BaseStream;
            frames=new StreamWriter(FileAt("live.csv"));
            string header="frame,unity,time,clock,action_t,action,state,returning,overlay,u0,v0,u1,v1,displayed,heading,read_at,bodies,units,unresolved";
#if CITY_RAIL
            header+=",pose,newest,zoom,joint,focus_x,focus_y,residual,stroke,guides,rect_x,rect_y,rect_w,rect_h,reference,completed";
            targets=new StreamWriter(FileAt("tabs.csv"));
            targets.WriteLine("frame,link,orange_x,orange_y,white_x,white_y");
#endif
            frames.WriteLine(header);
            pixels=new Texture2D(w,h,TextureFormat.RGB24,false);
            StartCoroutine(RecordLive());
        }
        private double RenderTime(){
            var sm=Singleton<SimulationManager>.instance;
            return (long)sm.m_referenceFrameIndex-FirstGameFrame+(double)sm.m_referenceTimer;
        }
        partial void DrawReplay(){
            if(error!=null)throw new Exception("Video "+error);
            if(Clock<0){live.Show(0,"BASE",0,false);return;}
            if(Time.captureFramerate!=filmRate)Time.captureFramerate=filmRate;
            aimed=RenderTime();
            if(aimed<0||aimed>duration)return;
#if CITY_RAIL
            // A Unity frame can be in advance of the simulation thread.
            // Select the latest fully published observation no later than the
            // scene reference. This changes presentation only, never traffic.
            referenceTime=aimed;
            completed=PublishedTick;
            if(completed<0)return;
            aimed=Math.Min(aimed,(double)completed);
#endif
            lock(captions){
                while(captions.Count>0&&captions.Peek().at<=aimed){
                    cue=captions.Dequeue();
                    if(cue.action=="DROP")signalReturn=cue.at+Current.missingAt;
                }
            }
            displayed=cue.action;
            if((displayed=="DROP"||displayed=="NO_SIGNAL")&&aimed>=signalReturn)displayed="DRAIN";
            lock(scans){
                while(scans.Count>0&&scans.Peek().at<=aimed)lastScan=scans.Dequeue();
            }
            live.Scan(lastScan.at,lastScan.bodies,lastScan.units,lastScan.unresolved);
#if CITY_RAIL
            live.follower.Update(aimed,cue.at,displayed,cue.state,cue.returning);
#endif
            live.Show((int)aimed,displayed,cue.state,cue.returning);
            prepared=Time.frameCount;
        }
        private IEnumerator RecordLive(){
            var end=new WaitForEndOfFrame();
            while(live!=null&&error==null){
                yield return end;
                if(live==null)yield break;
                if(Clock<0||prepared!=Time.frameCount||aimed<=recordedTime||aimed<0)continue;
                try{
                    if(Screen.width!=w||Screen.height!=h)throw new Exception("Capture resolution changed");
                    var camera=ToolsModifierControl.cameraController.m_camera;
                    Vector3 a=camera.WorldToViewportPoint(live.a),b=camera.WorldToViewportPoint(live.b);
                    if(a.z<=0||b.z<=0||b.x<=a.x)throw new Exception("Study guide orientation");
                    pixels.ReadPixels(new Rect(0,0,w,h),0,0,false);
                    var rgb=pixels.GetRawTextureData();
                    if(rgb.Length!=w*h*3)throw new Exception("RGB size changed");
                    feed.Write(rgb,0,rgb.Length);
                    string details="";
                    bool capture=images==64||images%768==320||(cue.state==3&&images%(filmRate*4)==0);
#if CITY_RAIL
                    details=live.follower.Inspect(images,camera,targets,live.borderDrawn)+","+
                        referenceTime.ToString("R",Inv)+","+completed;
                    if((live.follower.working&&images%12==0)||images==24||images==48)capture=true;
                    if(images%128==0)targets.Flush();
#endif
                    frames.WriteLine(images+","+Time.frameCount+","+aimed.ToString("R",Inv)+","+Clock+","+
                         cue.at+","+cue.action+","+cue.state+","+(cue.returning?1:0)+","+live.drawn+","+
                         a.x.ToString("F4",Inv)+","+a.y.ToString("F4",Inv)+","+b.x.ToString("F4",Inv)+","+b.y.ToString("F4",Inv)+","+displayed+","+
                         live.heading+","+lastScan.at+","+lastScan.bodies+","+lastScan.units+","+lastScan.unresolved+details);
                    if(images%128==0)frames.Flush();
                    if(capture){
                        File.WriteAllBytes(FileAt("live-"+images+".png"),pixels.EncodeToPNG());
                    }
                    recordedTime=aimed;images++;
                }catch(Exception e){error=e.ToString();}
            }
        }
        partial void EndReplay(){
            Time.captureFramerate=originalRate;
            if(live!=null){live.Dispose();live=null;}
            if(pixels!=null)Destroy(pixels);
            if(frames!=null)frames.Dispose();
#if CITY_RAIL
            if(targets!=null)targets.Dispose();
#endif
            if(encoder!=null){
                try{
                    if(feed!=null)feed.Close();
                    if(!encoder.WaitForExit(12000)){
                        if(!encoder.HasExited)encoder.Kill();
                        throw new Exception("Video close timeout");
                    }
                    if(encoder.ExitCode!=0)throw new Exception("Video exit "+encoder.ExitCode+" "+encoder.StandardError.ReadToEnd());
                    if(error!=null||images<1)throw new Exception("Incomplete live footage "+error);
                    Log("Recorded live images="+images+" fps="+filmRate);
                }catch(Exception e){Log("ERROR finalising live capture "+e);}
                finally{encoder.Dispose();}
            }
        }
    }
}
