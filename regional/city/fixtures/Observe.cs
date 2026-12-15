// Compiled only for a paused survey. No result or rendering arguments are modified.
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using ColossalFramework;
using HarmonyLib;
using ColossalFramework.UI;
using UnityEngine;

namespace TidalCity {
    internal static class Fixtures {
        internal static readonly ushort[] Segments={35778,5620,35006,2739,33685,10430};
        private const string Owner="tidal.city.readonly.fixtures";
        private static readonly List<MethodInfo> patched=new List<MethodInfo>();
        private static Harmony api;
        private static MethodInfo observer;
        private static int watch=-1,pass;
        private static ushort focus;
        private static StreamWriter catalog;
        private static Mesh lamp;
        private static float lampScale;
        private static int lamps;
        private static bool measured;
#if CITY_GRADE
        private static StreamWriter materials;
#endif
        internal static void Measure(){
            if(lamp==null||measured)return;
            measured=true;
            using(var file=new StreamWriter(Host.FileAt("light-base.csv"))){
                file.WriteLine("resolution,ray,x0,x1,rows,pixels,scale");
                foreach(int n in new int[]{512,1024})LowerBand.Measure(lamp,lampScale,n,file);
            }
        }
        internal static void Start(){
            if(!CitiesHarmony.API.HarmonyHelper.IsHarmonyInstalled)throw new Exception("CitiesHarmony missing");
            catalog=new StreamWriter(Host.FileAt("fixtures.csv"));
            catalog.WriteLine("shot,focus,frame,segment,name,x,y,z,metres_w,metres_h,metres_d,scale,yaw,active,lower_radius_m");
#if CITY_GRADE
            materials=new StreamWriter(Host.FileAt("materials.csv"));
            materials.WriteLine("shot,frame,segment,name,x,y,z,decal,shader");
#endif
            observer=typeof(Fixtures).GetMethod("Record",BindingFlags.Public|BindingFlags.Static);
            api=new Harmony(Owner);
            foreach(var m in typeof(PropInstance).GetMethods(BindingFlags.Public|BindingFlags.Static)){
                var a=m.GetParameters();
                if(m.Name!="RenderInstance"||(a.Length!=9&&a.Length!=15)||a[1].ParameterType!=typeof(PropInfo)||
                   a[2].ParameterType!=typeof(InstanceID)||a[3].ParameterType!=typeof(Vector3)||
                   a[5].ParameterType!=typeof(float)||a[8].ParameterType!=typeof(bool))continue;
                api.Patch(m,prefix:new HarmonyMethod(observer));patched.Add(m);
            }
            if(patched.Count!=2)throw new Exception("Unknown net prop render signatures");
            Host.Log("Fixture observers ready count="+patched.Count);
        }
        internal static void Watch(int shot,ushort segment,int frame){
            pass=shot;focus=segment;watch=frame;
        }
        // Reduce a readable mesh to one conservative radius below 1.5 m
        // above its base. Edges crossing the cut contribute too. A negative
        // result is unknown. No vertex or index buffers leave the renderer.
        private static float LowerRadius(Mesh mesh,float scale){
            if(mesh==null||!mesh.isReadable||scale<=0)return -1f;
            try{
                var v=mesh.vertices;
                var indices=mesh.triangles;
                float high=1.5f/scale;
                float best=-1;
                for(int i=0;i<indices.Length;i+=3){
                    for(int k=0;k<3;k++){
                        var a=v[indices[i+k]];
                        var b=v[indices[i+(k+1)%3]];
                        if(a.y>high&&b.y>high)continue;
                        if(a.y<=high)best=Mathf.Max(best,a.x*a.x+a.z*a.z);
                        if((a.y<=high)==(b.y<=high))continue;
                        var cut=Vector3.Lerp(a,b,(high-a.y)/(b.y-a.y));
                        best=Mathf.Max(best,cut.x*cut.x+cut.z*cut.z);
                    }
                }
                return best<0?-1f:Mathf.Sqrt(best)*scale;
            }catch(Exception e){Host.Log("Fixture radius unavailable "+e.GetType().Name);return -1f;}
        }
        public static void Record(PropInfo info,InstanceID id,Vector3 position,float scale,float angle,bool active){
            if(watch<0||id.NetSegment!=focus||Time.frameCount!=watch)return;
            Vector3 s=info.m_generatedInfo.m_size*scale;
            string key=info.name.Replace(',',' ').Replace('\r',' ').Replace('\n',' ');
            if(key=="Avenue Light"){
                if(lamps>0&&(info.m_mesh!=lamp||lampScale!=scale))Host.Log("ERROR Lamp geometry differs");
                lamp=info.m_mesh;lampScale=scale;lamps++;
            }
#if CITY_GRADE
            string shader=info.m_material==null||info.m_material.shader==null?"unknown":info.m_material.shader.name;
            materials.WriteLine(string.Format(System.Globalization.CultureInfo.InvariantCulture,
                "{0},{1},{2},{3},{4:R},{5:R},{6:R},{7},{8}",pass,watch,id.NetSegment,key,
                position.x,position.y,position.z,info.m_isDecal?1:0,shader.Replace(',',' ')));
#endif
            catalog.WriteLine(string.Format(System.Globalization.CultureInfo.InvariantCulture,
                "{0},{1},{2},{3},{4},{5:R},{6:R},{7:R},{8:R},{9:R},{10:R},{11:R},{12:R},{13},{14:R}",
                pass,focus,watch,id.NetSegment,key,position.x,position.y,position.z,s.x,s.y,s.z,scale,angle,active?1:0,LowerRadius(info.m_mesh,scale)));
        }
        internal static void Stop(){
            watch=-1;
            Host.Log("Fixture lamp observations="+lamps+" measured="+measured);
#if CITY_GRADE
            if(materials!=null){materials.Dispose();materials=null;}
#endif
            if(catalog!=null){catalog.Dispose();catalog=null;}
            foreach(var m in patched)api.Unpatch(m,observer);
            patched.Clear();
        }
    }

    public sealed partial class Host {
        private readonly Backdrop fixtureBackdrop=new Backdrop();
        private UIPanel anchorPanel;
        private StreamWriter stations;
        private int shot,arrived;
        private bool waiting;
        private Texture2D bitmap;
        private bool Playback(){
            if(!Singleton<SimulationManager>.instance.SimulationPaused)throw new Exception("Unpaused survey");
            if(stations==null){
                ConfirmAudio("fixture observation");
                if(File.ReadAllText(FileAt("capture.txt")).Trim()!="Fixtures")throw new Exception("Not a fixture pass");
                Fixtures.Start();
                anchorPanel=UIView.GetAView().AddUIComponent(typeof(UIPanel)) as UIPanel;
                anchorPanel.size=Vector2.zero;
                stations=new StreamWriter(FileAt("stations.csv"));
                stations.WriteLine("shot,segment,frame,paused,camera_x,camera_y,camera_z,target_x,target_y,target_z");
                arrived=Time.frameCount;
                var info=Singleton<InfoManager>.instance;
                if(info.CurrentMode!=InfoManager.InfoMode.None)info.SetCurrentMode(InfoManager.InfoMode.None,InfoManager.SubInfoMode.Default);
                bitmap=new Texture2D(Screen.width,Screen.height,TextureFormat.RGB24,false);
            }
            fixtureBackdrop.Keep(UIView.GetAView(),anchorPanel,false);
            if(shot==2*Fixtures.Segments.Length){
                Log("Fixture survey finished views="+shot);return true;
            }
            ushort segment=Fixtures.Segments[shot%Fixtures.Segments.Length];
            NetManager net=Singleton<NetManager>.instance;
            var s=net.m_segments.m_buffer[segment];
            var a=net.m_nodes.m_buffer[s.m_startNode].m_position;
            var b=net.m_nodes.m_buffer[s.m_endNode].m_position;
            if((s.m_flags&NetSegment.Flags.Created)==0||s.Info.name!="Medium Road")throw new Exception("Changed road "+segment);
            Vector3 centre=(a+b)*.5f;
            float yaw=Mathf.Atan2(a.z-b.z,b.x-a.x)*Mathf.Rad2Deg+(shot>=Fixtures.Segments.Length?180:0);
            var cam=ToolsModifierControl.cameraController;
            cam.m_unlimitedCamera=true;
            cam.DisableFocusEffects();
            cam.m_freeCamera=false;
            cam.SetOverrideModeOn(centre,new Vector2(yaw,62),Mathf.Max(90f,Vector3.Distance(a,b)*1.25f));
            if(!waiting&&Time.frameCount>=arrived+70){
                waiting=true;
                Fixtures.Watch(shot,segment,Time.frameCount);
                StartCoroutine(Observe(centre,segment));
            }
            return false;
        }
        private static string Location(Vector3 v){
            return v.x.ToString("R",Inv)+","+v.y.ToString("R",Inv)+","+v.z.ToString("R",Inv);
        }
        private IEnumerator Observe(Vector3 centre,ushort segment){
            yield return new WaitForEndOfFrame();
            Vector3 origin=ToolsModifierControl.cameraController.m_camera.transform.position;
            uint t=Singleton<SimulationManager>.instance.m_currentFrameIndex;
            stations.WriteLine(shot+","+segment+","+Time.frameCount+","+t+","+Location(origin)+","+Location(centre));
            bitmap.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0,false);
            File.WriteAllBytes(FileAt("station-"+shot+".png"),bitmap.EncodeToPNG());
            Log("Observed fixtures "+segment+" frame="+Time.frameCount);
            try{Fixtures.Measure();}catch(Exception e){Log("Band sample error "+e);}
#if CITY_GRADE
            if(shot==0){
                try{TemplateLevel.Test();}
                catch(Exception e){Log("Template probe failure "+e);}
            }
#endif
            arrived=Time.frameCount;waiting=false;shot++;
        }
        partial void EndReplay(){
            Fixtures.Stop();
            fixtureBackdrop.Dispose();
            if(anchorPanel!=null)Destroy(anchorPanel.gameObject);
            if(stations!=null)stations.Dispose();
            if(bitmap!=null)Destroy(bitmap);
        }
    }
}
