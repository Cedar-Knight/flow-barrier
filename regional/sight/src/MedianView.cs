using System;
using UnityEngine;
using ColossalFramework;

namespace TidalSight {
    // No per-body access. The private camera renders game geometry and the
    // actual moving barrier, independent of the player's panorama.
    internal sealed class MedianView : MonoBehaviour {
        private const int W=OpticalPipe.Width,H=OpticalPipe.Height;
        private Camera lens;
        private ToneMapping meter,mapping;
        private delegate void TonePass(RenderTexture input,RenderTexture output);
        private TonePass light;
        private RenderTexture rt,color;
        private Texture2D pixels;
        private OpticalPipe link;
        private int site,round,index,epoch,rendering=-1;
        private float offset;
        private double tick,last=-100;
        private bool stopped;
#if SHOW_TEST
        private bool blackout;
        private ExposureCheck audit;
#endif
        internal string Problem;

        internal void Setup(Camera primary,OpticalPipe pipe,int address){
            site=address;link=pipe;
#if SHOW_TEST
            audit=new ExposureCheck(site);
            blackout=System.IO.File.Exists(Host.FileAt("drop-camera.txt"));
            if(blackout)Host.Log("TEST camera blackout "+site+" full duration");
#endif
            rt=new RenderTexture(W,H,24,RenderTextureFormat.ARGBHalf,RenderTextureReadWrite.Linear);
            color=new RenderTexture(W,H,0,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB);
            rt.antiAliasing=1;
            if(!rt.Create()||!color.Create())throw new Exception("Camera texture");
            pixels=new Texture2D(W,H,TextureFormat.RGB24,false);
            lens=gameObject.AddComponent<Camera>();
            lens.enabled=false;
            lens.CopyFrom(primary);
            lens.enabled=false;
            lens.rect=new Rect(0,0,1,1);lens.targetTexture=rt;
            lens.aspect=W/(float)H;lens.fieldOfView=OpticalPipe.Fov;
            lens.depth=primary.depth+2+site;
            lens.nearClipPlane=.5f;lens.farClipPlane=550;
            lens.orthographic=false;lens.useOcclusionCulling=false;
            lens.allowHDR=true;lens.depthTextureMode=DepthTextureMode.None;
            lens.renderingPath=RenderingPath.DeferredLighting;
            meter=primary.GetComponent<ToneMapping>();
            if(meter==null||meter.m_Shader==null)throw new Exception("Tone mapping");
            var holder=new GameObject("Tidal / exposure");
            holder.transform.parent=transform;
            holder.AddComponent<Camera>().enabled=false;
            mapping=holder.AddComponent<ToneMapping>();
            foreach(var field in typeof(ToneMapping).GetFields(System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.Public))
                field.SetValue(mapping,field.GetValue(meter));
            var method=typeof(ToneMapping).GetMethod("OnRenderImage",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic);
            light=(TonePass)Delegate.CreateDelegate(typeof(TonePass),mapping,method);
            lens.clearFlags=CameraClearFlags.SolidColor;
            lens.backgroundColor=new Color(.59f,.73f,.83f);
            lens.ResetProjectionMatrix();lens.ResetWorldToCameraMatrix();
            lens.ResetCullingMatrix();
            transform.rotation=Quaternion.LookRotation(Vector3.right,Vector3.up)*Quaternion.Euler(OpticalPipe.Pitch,0,0);
        }

        // Lateral rail at a fixed chainage. Interpolate BETWEEN the actual
        // pins during the snake motion, including their longitudinal motion.
        internal static float Lateral(float x,Snapshot s){
            float origin=Stage.Median(s.Split);
            if(s.Phase!=Step.Transfer&&s.Phase!=Step.Check)return origin;
            if(s.Truck)return Stage.Barrier(x,s);
            var a=Articulation.Table;
            int k=s.DriveFrame;
            for(int j=0;j<Articulation.Count;j++){
                if(a.X[k,j]<=x&&a.X[k,j+1]>=x){
                    double u=(x-a.X[k,j])/(a.X[k,j+1]-a.X[k,j]);
                    return origin+(s.Next-s.Split)*(float)((1-u)*a.Z[k,j]+u*a.Z[k,j+1]);
                }
            }
            throw new Exception("Camera outside rail");
        }
        internal void Aim(Snapshot s,bool active){
            if(stopped)return;
            lens.enabled=false;
            if(Problem!=null)throw new Exception(Problem);
            if(!active||s.Round==0||s.Phase==Step.Complete||s.Phase==Step.Reset||s.Phase==Step.Setup||
               (site>=Profile.Count(s.SingleCamera))||!link.Available(site))return;
            if(round!=s.Round){round=s.Round;epoch=s.StartFrame;index=0;last=-100;}
            if(Now()<last+3.8)return;
            float x=Profile.At(s.SingleCamera,site);
            offset=-Lateral(x,s);
            // Local right is -world Z for an eastward lens.
            transform.position=Stage.Origin+new Vector3(x,OpticalPipe.Mount,Stage.Middle(1)-offset);
            lens.enabled=true;
        }
        private double Now(){
            var sm=Singleton<SimulationManager>.instance;
            return (long)sm.m_referenceFrameIndex-epoch+(double)sm.m_referenceTimer;
        }
        private void OnPreCull(){
            if(stopped||Problem!=null||!lens.enabled)return;
            tick=Now();
            if(tick>=0&&tick>=last+3.8)rendering=Time.frameCount;
        }
        private void OnPostRender(){
            if(stopped||Problem!=null||rendering!=Time.frameCount)return;
            rendering=-1;
            bool linear=GL.sRGBWrite;
            var previous=RenderTexture.active;
            try{
                rt.MarkRestoreExpected();
                mapping.m_Luminance=meter.m_Luminance;
                GL.sRGBWrite=true;light(rt,color);
                RenderTexture.active=color;
                pixels.ReadPixels(new Rect(0,0,W,H),0,0,false);
                byte[] data=pixels.GetRawTextureData();
#if SHOW_TEST
                if(blackout)System.Array.Clear(data,0,data.Length);
#endif
                if(Now()!=tick)throw new Exception("Optical exposure clock mismatch");
                if(link.Offer(round,site,index,tick,offset,data)){
#if SHOW_TEST
                    audit.Record(round,index,tick);
#endif
                    last=tick;index++;
                }
            }catch(Exception e){Problem=e.ToString();}
            finally{GL.sRGBWrite=linear;RenderTexture.active=previous;}
        }
        internal void Close(){
            if(stopped)return;
            stopped=true;
#if SHOW_TEST
            if(audit!=null){audit.Dispose();audit=null;}
#endif
            if(lens!=null){lens.enabled=false;lens.targetTexture=null;}
            if(rt!=null){rt.Release();Destroy(rt);}
            if(color!=null){color.Release();Destroy(color);}
            if(pixels!=null)Destroy(pixels);
        }
        private void OnDestroy(){Close();}
    }

    internal static class Profile {
        internal static int SingleSlot=2;
        internal static int Multiple=2;
        internal static int Count(bool single){return single?1:Multiple;}
        internal static string Name(bool single){return "Vision"+Count(single);}
        internal static void Read(){
            SingleSlot=2;Multiple=2;
            string path=Host.FileAt("rig.txt");
            if(System.IO.File.Exists(path)){
                string[] fields=System.IO.File.ReadAllLines(path);
                int slot,n;
                if(fields.Length!=2||!int.TryParse(fields[0],out slot)||slot<0||slot>4||
                   !int.TryParse(fields[1],out n)||(n!=2&&n!=5))throw new Exception("Invalid camera rig");
                SingleSlot=slot;Multiple=n;
            }
            Host.Log("Optical site "+SingleSlot+" array "+Multiple);
        }
        internal static float At(bool single,int station){
            if(station<0||station>=Count(single))throw new ArgumentException("Unknown site");
            // Physically use the same two endpoints for both arrays. Additional
            // three addresses proceed left-to-right across the interior.
            int slot=single?SingleSlot:station==0?0:station==1?4:station-1;
            return -61f+18f*slot;
        }
        internal static string Caption(bool single,int station){
            int position=(int)(At(single,station)+25f);
            if(position==0)return "中央相机";
            return (position<0?"西 ":"东 ")+Math.Abs(position)+" m";
        }
    }
}
