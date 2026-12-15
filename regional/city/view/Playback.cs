using System;
using System.IO;
using System.Collections;
using ColossalFramework;
using UnityEngine;
namespace TidalCity {
    public sealed partial class Host {
        private RoadLayer layer;
        private RoadHud hud;
        private int viewStart,rendered;
        private bool recorded,clip,manual,rehearse;
        private float zoomTime,zoomLevel;
        private string fault;
        private Texture2D framePixels;
        private StreamWriter frameInfo;
        private FileStream stream;
        private const int Fps=24;
        private int Images{get{return layer.Sides*2*(clip?Fps*4:1);}}
        private bool Playback(){
            if(recorded)return true;
            if(fault!=null)throw new Exception(fault);
            if(File.Exists(FileAt("stop.txt")))throw new Exception("Stopped playback");
            var cam=ToolsModifierControl.cameraController;
            if(layer==null){
                ConfirmAudio("baseline playback");
                string mode=File.ReadAllText(FileAt("capture.txt")).Trim();
                clip=mode=="Clip";
                rehearse=mode=="Rehearsal";
                manual=mode=="Watch";
#if CITY_WATCH
                if(!manual)throw new Exception("The public player only accepts historical playback");
#else
                if(manual)throw new Exception("Background runs cannot open a player");
#endif
                cam.m_unlimitedCamera=true;
                cam.DisableFocusEffects();
                cam.m_freeCamera=false;
                layer=new RoadLayer();
                hud=new RoadHud(layer,manual||rehearse||(clip&&layer.Overview));
                if(manual&&layer.Overview){layer.all=true;hud.Select(2,layer.anchor,false);}
                layer.enabled=true;
                viewStart=Time.frameCount;
                zoomTime=Time.realtimeSinceStartup;
                if(!manual){
                frameInfo=new StreamWriter(FileAt("images.csv"));
                frameInfo.WriteLine("image,unity,background_frame,source_frame,tick,run,zoom,observed,drawn,mode,x,y,z,rx,ry,rz,fx,fy,fz,width,height,points,outside,x0,x1,y0,y1,clicks,overlay_frame");
                StartCoroutine(Collect());
                }
            }
            var info=Singleton<InfoManager>.instance;
            if(info.CurrentMode!=InfoManager.InfoMode.TrafficRoutes)
                info.SetCurrentMode(InfoManager.InfoMode.TrafficRoutes,InfoManager.SubInfoMode.Paths);
            int step=layer.anchor;
            if(Time.frameCount-viewStart<5||Time.frameCount%16==0)hud.Isolate();
            if(hud.InClip){
                if(hud.TickScene())recorded=true;
                return false;
            }
            int i=rendered;
            bool detail;
            float k;
            int side;
            if(manual){
                if(hud.leaveRequested){Log("Player exit requested");return true;}
                float now=Time.realtimeSinceStartup;
                hud.Advance(now);
                zoomLevel=Mathf.MoveTowards(zoomLevel,layer.detail?1f:0f,Mathf.Clamp(now-zoomTime,0,.15f)/.72f);
                zoomTime=now;k=Mathf.SmoothStep(0f,1f,zoomLevel);
                side=layer.Side;step=layer.selected%layer.steps;detail=layer.detail;
            }else if(clip){
                side=(i/(4*Fps))%layer.Sides;
                int switchAt=layer.Sides*4*Fps;
                detail=i>=switchAt;
                k=Mathf.SmoothStep(0f,1f,Mathf.Clamp01((i-switchAt+.4f*Fps)/(1.1f*Fps)));
                // Identical forward play for both runs, then hold the same
                // evaluation window so that the two views can be compared.
                // Full-run recordings retain the same 32,768-tick interval
                // across every arm, including the camera movement.
                if(!layer.Overview)step=Math.Max(0,step-5+Math.Min(5,(i%(4*Fps))/(Fps/2)));
            }else{
                detail=i>=layer.Sides;
                side=i%layer.Sides;k=detail?1f:0f;
            }
            if(!manual&&hud.clicks==0){
                if(Time.frameCount<=viewStart+3)return false;
                hud.Exercise();
                if(rehearse||(clip&&layer.Overview)){hud.CheckTransport();hud.TestOverview();}
            }
            if(!manual)hud.Navigate(side,step,detail);
            Vector3 wide=new Vector3(-580,300,-1330);
            Vector3 axis=layer.right-layer.left;
            float yaw=Mathf.Atan2(-axis.z,axis.x)*Mathf.Rad2Deg;
            if(yaw>90)yaw-=180;
            if(yaw< -90)yaw+=180;
            yaw+=yaw>=0?-14:14;
            float reach=Mathf.Max(292f,layer.length*1.44f);
            Vector3 near=(layer.left+layer.right)*.5f+Quaternion.Euler(0,yaw,0)*new Vector3(-reach*.128f,0,-reach*.025f);
            cam.SetOverrideModeOn(Vector3.Lerp(wide,near,k),Vector2.Lerp(new Vector2(0,76),new Vector2(yaw,62),k),
                Mathf.Lerp(5680f,reach,k));
            return false;
        }
        private IEnumerator Collect(){
            var endFrame=new WaitForEndOfFrame();
            while(layer!=null&&!recorded&&fault==null){
                yield return endFrame;
                if(layer==null)yield break;
                if(rehearse&&rendered==Images){
                    try{hud.SampleScene(framePixels);}
                    catch(Exception e){fault=e.ToString();}
                    continue;
                }
                if(Time.frameCount-viewStart<(rendered==0?64:clip?1:rendered==layer.Sides?64:16))continue;
                try{
                    WriteImage();
                    viewStart=Time.frameCount;
                }catch(Exception e){fault=e.ToString();}
            }
        }
        private void WriteImage(){
            var sm=Singleton<SimulationManager>.instance;
            var cam=ToolsModifierControl.cameraController.m_camera;
            var info=Singleton<InfoManager>.instance;
            if(!sm.SimulationPaused)throw new Exception("Moving background");
            int w=Screen.width,h=Screen.height;
            if(framePixels==null){
                framePixels=new Texture2D(w,h,TextureFormat.RGB24,false);
                if(clip)stream=new FileStream(FileAt("view.rgb"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,1024*1024);
            }
            if(framePixels.width!=w||framePixels.height!=h)throw new Exception("Resolution change");
            var t=cam.transform;
            var position=t.position;
            var rotation=t.eulerAngles;
            var forward=t.forward;
            var p=layer.Current;
            framePixels.ReadPixels(new Rect(0,0,w,h),0,0,false);
            if(clip){
                var rgb=framePixels.GetRawTextureData();
                if(rgb.Length!=w*h*3)throw new Exception("Readback length");
                stream.Write(rgb,0,rgb.Length);
            }
            if(!clip||rendered%96==72)File.WriteAllBytes(FileAt("view-"+rendered+".png"),framePixels.EncodeToPNG());
            frameInfo.WriteLine(rendered+","+Time.frameCount+","+sm.m_currentFrameIndex+","+p.frame+","+p.tick+","+
                layer.Side+","+(layer.detail?1:0)+","+layer.Observed+","+layer.drawn+","+info.CurrentMode+","+
                Triple(position)+","+Triple(rotation)+","+Triple(forward)+","+w+","+h+","+
                layer.Extent(cam)+","+hud.clicks+","+layer.frame);
            if(rendered%24==0||!clip){
                Log("Replay image "+rendered+" t="+p.tick+" group="+p.run+" draws="+layer.drawn+" mode="+info.CurrentMode+
                    " overlayFrame="+layer.frame+" unity="+Time.frameCount);
                frameInfo.Flush();
            }
            if(++rendered==Images){
                if(rehearse&&hud.HasClip)hud.TestScene();
                else recorded=true;
                Log("Replay finished count="+rendered+" draws="+layer.rounds);
            }
        }
        private static string Triple(Vector3 v){
            return v.x.ToString("R",Inv)+","+v.y.ToString("R",Inv)+","+v.z.ToString("R",Inv);
        }
        partial void EndReplay(){
            if(layer!=null)layer.enabled=false;
            layer=null;
            if(frameInfo!=null)frameInfo.Dispose();
            if(stream!=null)stream.Dispose();
            if(framePixels!=null)Destroy(framePixels);
            if(hud!=null)hud.Dispose();
        }
    }
}
