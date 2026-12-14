// A finite camera with its own pose and render target. No backbuffer capture.
// Score and mask passes happen only AFTER writing the unmodified RGB view.
using System;
using System.IO;
using System.Globalization;
using System.Collections.Generic;
using System.Text;
using ColossalFramework;
using UnityEngine;

namespace TidalOptics {
    internal sealed class View {
        public readonly string Key;
        public readonly int Segment,Count,Every;
        public readonly float Height,Pitch,Fov,StartOffset,EndOffset,Hour,Rain,Fog;
        public readonly Vector3 Start,Along,Right,Up;
        public const int W=640,H=360;
        internal static readonly CultureInfo English=CultureInfo.InvariantCulture;
        private static float F(string x){return float.Parse(x,English);}
        public View(string row){
            string[] a=row.Split(',');
            if(a.Length!=18)throw new ArgumentException("Camera profile");
            Key=a[0];Segment=int.Parse(a[1]);Count=int.Parse(a[2]);Every=int.Parse(a[3]);
            Start=new Vector3(F(a[4]),F(a[5]),F(a[6]));
            Along=new Vector3(F(a[7]),F(a[8]),F(a[9])).normalized;
            Right=Vector3.Cross(Vector3.up,Along).normalized;
            Up=Vector3.Cross(Along,Right).normalized;
            Height=F(a[10]);Pitch=F(a[11]);Fov=F(a[12]);StartOffset=F(a[13]);EndOffset=F(a[14]);
            Hour=F(a[15]);Rain=F(a[16]);Fog=F(a[17]);
            if(!System.Text.RegularExpressions.Regex.IsMatch(Key,"^[A-Za-z0-9_-]{1,40}$")||
               Count<1||Count>25000||Every<1||Every>30||Segment<1||Segment>36863||
               !(Hour>=0&&Hour<24&&Rain>=0&&Rain<=1&&Fog>=0&&Fog<=1&&Height>=3&&Height<=24&&Pitch>=5&&Pitch<=70&&Fov>=20&&Fov<=80&&
               Mathf.Abs(StartOffset)<=6&&Mathf.Abs(EndOffset)<=6&&Along.sqrMagnitude>.95f&&
               Right.sqrMagnitude>.95f&&Start.sqrMagnitude<2e8f))throw new ArgumentException("Invalid camera");
        }
        public float Offset(int i){
            float t=Mathf.Clamp01((i/(float)Math.Max(1,Count-1)-.25f)*2f);
            return Mathf.Lerp(StartOffset,EndOffset,t*t*(3-2*t));
        }
        public Vector3 Local(Vector3 v){
            return new Vector3(Vector3.Dot(v,Right),Vector3.Dot(v,Up),Vector3.Dot(v,Along));
        }
    }

    public sealed class Station : MonoBehaviour {
        internal bool Finished;
        internal string Error;
        private Camera lens;
        private RenderTexture rt,color;
        private ToneMapping meter,mapping;
        private delegate void TonePass(RenderTexture input,RenderTexture output);
        private TonePass light;
        private Texture2D pixels;
        private Material ink;
        private View spec;
        private FileStream frames,instances,isolated,atlas,checks;
        private StreamWriter poses,clock,models;
        private Camera checkCamera;
        private RenderTexture checkRT;
        private const int CompareInterval=24;
        private int proof=-1;
        private uint refIndex;
        private float refTimer;
        private int index,totalUses,seen;
        private float offset;
        private double at=-1,last=-1;
        private int rendering=-1;
        private bool stopped;
        private readonly Dictionary<int,int> labels=new Dictionary<int,int>();
        private readonly Dictionary<ushort,Life> live=new Dictionary<ushort,Life>();
        private static string F(float f){return f.ToString("0.######",View.English);}
        private static string P(Vector3 p){return F(p.x)+","+F(p.y)+","+F(p.z);}
        private static FileStream Output(string folder,string name){
            return new FileStream(Path.Combine(folder,name),FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536);
        }
        private static StreamWriter Table(string folder,string name,string header){
            var w=new StreamWriter(Output(folder,name),new UTF8Encoding(false));
            w.NewLine="\n";w.WriteLine(header);return w;
        }
        internal void Setup(View v,Camera primary){
            spec=v;
            string dir=Host.FileAt(spec.Key);
            if(Directory.Exists(dir))throw new Exception("Existing camera output");
            Directory.CreateDirectory(dir);
            frames=Output(dir,"rgb.raw");instances=Output(dir,"id.raw");isolated=Output(dir,"over.raw");
            atlas=Output(dir,"atlas.raw");checks=Output(dir,"checks.raw");
            poses=Table(dir,"poses.csv","frame,slot,vehicle,track,model,x,y,z,rx,ry,rz,ux,uy,uz,fx,fy,fz,px,py,depth,flags,leader,parked,cx,cy,cz,w,h,l,scale,tile,visible_2d");
            clock=Table(dir,"frames.csv","frame,unity,game,reference,timer,offset,height,pitch,fov,night,rain,fog,draws,hour,cloud,wet,exposure,proof");
            models=Table(dir,"models.csv","model,name,type,layer,cx,cy,cz,w,h,l,bounds_w,bounds_h,bounds_l");
            rt=new RenderTexture(View.W,View.H,24,RenderTextureFormat.ARGBHalf,RenderTextureReadWrite.Linear);
            color=new RenderTexture(View.W,View.H,0,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB);
            if(!color.Create())throw new Exception("Colour target");
            rt.antiAliasing=1;
            if(!rt.Create())throw new Exception("Render target");
            pixels=new Texture2D(View.W,View.H,TextureFormat.RGB24,false);
            var shader=Shader.Find("Unlit/Color")??Shader.Find("Hidden/Internal-Colored");
            if(shader==null)throw new Exception("No ID shader");
            ink=new Material(shader);
            if(ink.HasProperty("_ZWrite"))ink.SetInt("_ZWrite",1);
            if(ink.HasProperty("_SrcBlend"))ink.SetInt("_SrcBlend",1);
            if(ink.HasProperty("_DstBlend"))ink.SetInt("_DstBlend",0);
            lens=gameObject.AddComponent<Camera>();
            lens.enabled=false;
            lens.CopyFrom(primary);
            lens.rect=new Rect(0,0,1,1);
            lens.targetTexture=rt;
            lens.aspect=View.W/(float)View.H;
            lens.fieldOfView=v.Fov;
            lens.depth=primary.depth+2;
            lens.nearClipPlane=.5f;lens.farClipPlane=550;
            lens.orthographic=false;
            lens.useOcclusionCulling=false;
            lens.allowHDR=true;
            lens.depthTextureMode=DepthTextureMode.None;
            lens.renderingPath=RenderingPath.DeferredLighting;
            // Use a local instance of the stock game exposure effect on our
            // own linear target. The player's camera stays untouched.
            meter=primary.GetComponent<ToneMapping>();
            if(meter==null||meter.m_Shader==null)throw new Exception("Stock tone mapper");
            var holder=new GameObject("Tidal / exposure");
            holder.transform.parent=transform;
            holder.AddComponent<Camera>().enabled=false;
            mapping=holder.AddComponent<ToneMapping>();
            foreach(var field in typeof(ToneMapping).GetFields(System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.Public))
                field.SetValue(mapping,field.GetValue(meter));
            var effect=typeof(ToneMapping).GetMethod("OnRenderImage",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic);
            light=(TonePass)Delegate.CreateDelegate(typeof(TonePass),mapping,effect);
            Host.Log("Exposure "+meter.m_Type+" "+F(meter.m_Luminance)+" gamma="+F(meter.m_ToneMappingGamma)+
                    " enabled="+meter.enabled+" hdr="+primary.allowHDR+" "+meter.m_Shader.name);
            lens.clearFlags=CameraClearFlags.SolidColor;
            lens.backgroundColor=new Color(.59f,.73f,.83f);
            lens.ResetProjectionMatrix();lens.ResetWorldToCameraMatrix();
            lens.ResetCullingMatrix();
            Move();
            Host.Log("Camera "+v.Key+" primary="+primary.name+" path="+primary.actualRenderingPath+
                " origin="+P(transform.position)+" forward="+P(transform.forward)+" shader="+shader.name+
                " cull="+lens.cullingMask+" srgb="+rt.sRGB+" color="+QualitySettings.activeColorSpace);
            var second=new GameObject("Tidal / alignment audit");
            second.transform.parent=transform;
            checkCamera=second.AddComponent<Camera>();
            checkCamera.CopyFrom(lens);
            checkCamera.enabled=false;
            checkCamera.cullingMask=lens.cullingMask&~(1<<12);
            checkRT=new RenderTexture(View.W,View.H,24,RenderTextureFormat.ARGBHalf,RenderTextureReadWrite.Linear);
            if(!checkRT.Create())throw new Exception("Unable to allocate alignment target");
            checkCamera.targetTexture=checkRT;
            checkCamera.ResetWorldToCameraMatrix();
            checkCamera.ResetProjectionMatrix();
            checkCamera.ResetCullingMatrix();
            lens.enabled=true;
        }
        private void Move(){
            offset=spec.Offset(index);
            transform.position=spec.Start+spec.Up*spec.Height+spec.Right*offset;
            transform.rotation=Quaternion.LookRotation(spec.Along,spec.Up)*Quaternion.Euler(spec.Pitch,0,0);
        }

        private struct Life{internal int serial,model,tick;internal Vector3 last;}
        private struct Draw{
            internal Mesh mesh;
            internal Matrix4x4 body,zoom;
            internal Color id;
            internal float scale;
        }
        private List<Draw> actors=new List<Draw>();
        private readonly Dictionary<ulong,Mesh> geometry=new Dictionary<ulong,Mesh>();
        // Some stock lorries have a separate load mesh. Match the active
        // sub-mesh flags. Clear prefab vertex paint only on a local ID copy.
        private Mesh Shape(VehicleInfo info,int model,Vehicle.Flags flags,int gate,VehicleParked.Flags parked){
            ulong active=0;
            bool main=true;
            var sub=info.m_subMeshes;
            if(sub!=null){
                if(sub.Length>46)throw new Exception("Unexpected submesh count");
                for(int j=0;j<sub.Length;j++){
                    var part=sub[j];
                    if(parked!=0){
                        if((parked&(part.m_parkedFlagsRequired|part.m_parkedFlagsForbidden))!=part.m_parkedFlagsRequired||
                           part.m_vehicleFlagsRequired!=0)continue;
                    }else{
                        if((flags&(part.m_vehicleFlagsRequired|part.m_vehicleFlagsForbidden))!=part.m_vehicleFlagsRequired||
                           part.m_parkedFlagsRequired!=0||(part.m_variationMask&~(1<<(gate&31)))!=0)continue;
                    }
                    if(part.m_subInfo!=null)active|=1UL<<j;
                    else main=false;
                }
            }
            ulong key=(((active<<1)|(main?1UL:0UL))<<16)|(ushort)model;
            Mesh mesh;
            if(!geometry.TryGetValue(key,out mesh)){
                var items=new List<CombineInstance>();
                if(main)items.Add(new CombineInstance{mesh=info.m_mesh});
                if(active!=0)for(int j=0;j<sub.Length;j++){
                    if((active&(1UL<<j))!=0&&sub[j].m_subInfo.m_mesh!=null)
                        items.Add(new CombineInstance{mesh=sub[j].m_subInfo.m_mesh});
                }
                if(items.Count==0)return null;
                mesh=new Mesh();
                mesh.CombineMeshes(items.ToArray(),true,false);
                if(!mesh.isReadable||mesh.vertexCount<=0)throw new Exception("No geometry "+model);
                mesh.RecalculateBounds();
                var white=new Color32[mesh.vertexCount];
                for(int j=0;j<white.Length;j++)white[j]=new Color32(255,255,255,255);
                mesh.colors32=white;
                geometry[key]=mesh;
                if(active!=0||!main)Host.Log("Additional body "+model+" total="+items.Count+" mask="+active);
            }
            return mesh;
        }

        // Map a projected mesh into a non-overlapping tile. Counting its pixels
        // gives a denominator before occlusion by traffic, buildings or poles.
        private float Tile(Mesh mesh,Matrix4x4 body,ref Matrix4x4 zoom,out int slot){
            var b=mesh.bounds;
            float x0=2e5f,x1=-2e5f,y0=2e5f,y1=-2e5f;
            slot=-1;
            for(int i=0;i<8;i++){
                Vector3 q=b.center;
                q.x+=((i&1)==0?-1:1)*b.extents.x;
                q.y+=((i&2)==0?-1:1)*b.extents.y;
                q.z+=((i&4)==0?-1:1)*b.extents.z;
                Vector3 c=lens.WorldToViewportPoint(body.MultiplyPoint3x4(q));
                if(c.z<=.5f)return 0;
                x0=Mathf.Min(x0,c.x);x1=Mathf.Max(x1,c.x);
                y0=Mathf.Min(y0,c.y);y1=Mathf.Max(y1,c.y);
            }
            if(x1<=0||x0>=1||y1<=0||y0>=1)return 0;
            if(tiles>=96)throw new Exception("Increase atlas budget");
            slot=tiles++;
            float sx=.92f/12/Mathf.Max(.0001f,x1-x0),sy=.92f/8/Mathf.Max(.0001f,y1-y0);
            float tx=(slot%12+.5f)/12,ty=(slot/12+.5f)/8;
            zoom=Matrix4x4.identity;
            zoom.m00=sx;zoom.m11=sy;
            zoom.m03=2*tx-1-sx*(x0+x1-1);
            zoom.m13=2*ty-1-sy*(y0+y1-1);
            return sx*sy;
        }

        private string FrameInfo;
        private int tiles;
        private void Add(int vehicle,VehicleInfo info,int model,Vector3 pos,Quaternion rot,int lead,Vehicle.Flags flags,
                         int gate,VehicleParked.Flags parked){
            if(info==null||(info.m_vehicleType&VehicleInfo.VehicleType.Car)==0||info.m_mesh==null)return;
            Vector3 loc=spec.Local(pos-spec.Start);
            if(loc.z< -10||loc.z>111||Mathf.Abs(loc.x)>37||Mathf.Abs(loc.y)>14)return;
            int serial=0;
            if(parked==0){
                Life car;
                if(!live.TryGetValue((ushort)vehicle,out car)||car.model!=model||index-car.tick>4||
                   (loc-car.last).sqrMagnitude>25*25){
                    car=new Life{serial=++seen,model=model};
                }
                car.last=loc;car.tick=index;live[(ushort)vehicle]=car;
                serial=car.serial;
            }else serial=-vehicle;
            if(!labels.ContainsKey(model)){
                labels[model]=labels.Count+1;
                var b=info.m_mesh.bounds;
                models.WriteLine(model+","+info.name.Replace(',',' ')+","+info.m_vehicleAI.GetType().Name+
                    ","+info.m_prefabDataLayer+","+P(b.center)+","+P(b.size)+","+P(info.m_generatedInfo.m_size));
            }
            int k=actors.Count+1;
            if(k>215)throw new Exception("ID overflow");
            var px=lens.WorldToViewportPoint(pos);
            var mesh=Shape(info,model,flags,gate,parked);
            if(mesh==null)return;
            // Move the ID copy 10.5 cm along the viewing ray to disambiguate
            // equal depth against the original body. Keep the scene depth test.
            var xyz=pos+(transform.position-pos).normalized*.105f;
            var id=new Color((22+42*(k%6))/255f,(22+42*((k/6)%6))/255f,(22+42*(k/36))/255f,1);
            var draw=new Draw{mesh=mesh,body=Matrix4x4.TRS(xyz,rot,Vector3.one),id=id};
            int tile;
            draw.scale=Tile(mesh,draw.body,ref draw.zoom,out tile);
            actors.Add(draw);
            poses.WriteLine(index+","+k+","+vehicle+","+serial+","+model+","+P(loc)+","+
                P(spec.Local(rot*Vector3.right))+","+P(spec.Local(rot*Vector3.up))+","+
                P(spec.Local(rot*Vector3.forward))+","+F(px.x*View.W)+","+F((1-px.y)*View.H)+","+F(px.z)+","+
                (uint)flags+","+lead+","+(parked==0?0:1)+","+P(mesh.bounds.center)+","+P(mesh.bounds.size)+","+
                F(draw.scale)+","+tile+","+(tile>=0?1:0));
        }
        private void GetScene(){
            var sm=Singleton<SimulationManager>.instance;
            var weather=Singleton<WeatherManager>.instance;
            var buffer=Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
            actors.Clear();tiles=0;
            for(int i=1;i<buffer.Length;i++){
                if((buffer[i].m_flags&(Vehicle.Flags.Created|Vehicle.Flags.Deleted|Vehicle.Flags.Spawned))!=
                      (Vehicle.Flags.Created|Vehicle.Flags.Spawned))continue;
                if((buffer[i].GetLastFramePosition()-spec.Start).sqrMagnitude>172*172)continue;
                var info=buffer[i].Info;
                if(info==null||(info.m_vehicleType&VehicleInfo.VehicleType.Car)==0)continue;
                Vector3 pos;Quaternion rot;
                buffer[i].GetSmoothPosition((ushort)i,out pos,out rot);
                Add(i,info,buffer[i].m_infoIndex,pos,rot,buffer[i].m_leadingVehicle,buffer[i].m_flags,buffer[i].m_gateIndex,0);
            }
            var parked=Singleton<VehicleManager>.instance.m_parkedVehicles.m_buffer;
            for(int i=1;i<parked.Length;i++){
                if(((VehicleParked.Flags)parked[i].m_flags&(VehicleParked.Flags.Created|VehicleParked.Flags.Deleted))!=VehicleParked.Flags.Created||
                   (parked[i].m_position-spec.Start).sqrMagnitude>130*130)continue;
                Add(i,parked[i].Info,parked[i].m_infoIndex,parked[i].m_position,parked[i].m_rotation,0,0,0,(VehicleParked.Flags)parked[i].m_flags);
            }
            FrameInfo=index+","+Time.frameCount+","+sm.m_currentFrameIndex+","+refIndex+","+
                F(refTimer)+","+F(offset)+","+F(spec.Height)+","+F(spec.Pitch)+","+F(spec.Fov)+","+
                (sm.m_isNightTime?1:0)+","+F(weather.m_currentRain)+","+F(weather.m_currentFog)+","+actors.Count+","+
                F(sm.m_dayTimeFrame*SimulationManager.DAYTIME_FRAME_TO_HOUR)+","+F(weather.m_currentCloud)+","+
                F(weather.m_groundWetness)+","+F(meter.m_Luminance)+","+(index%CompareInterval==0?proof+1:-1);
            totalUses+=actors.Count;
        }
        private void OnPreCull(){
            if(stopped||Finished||Error!=null||lens==null)return;
            try{
                var sm=Singleton<SimulationManager>.instance;
                refIndex=sm.m_referenceFrameIndex;refTimer=sm.m_referenceTimer;
                at=refIndex+(double)refTimer;
                if(last>=0&&at-last<spec.Every-.05)return;
                Move();
                GetScene();
                rendering=Time.frameCount;
            }catch(Exception e){Error=e.ToString();}
        }

        private void Read(FileStream output){
            pixels.ReadPixels(new Rect(0,0,View.W,View.H),0,0,false);
            byte[] data=pixels.GetRawTextureData();
            if(data.Length!=View.W*View.H*3)throw new Exception("RGB length");
            output.Write(data,0,data.Length);
        }

        private void Proof(){
            // Same camera pose and timestamp. Removing only layer 12 provides a
            // sparse RGB check independent of the projected instance masks.
            checkCamera.transform.position=transform.position;
            checkCamera.transform.rotation=transform.rotation;
            checkCamera.Render();
            GL.sRGBWrite=true;
            light(checkRT,color);
            RenderTexture.active=color;
            Read(checks);
            proof++;
        }

        private void OnPostRender(){
            if(stopped||Finished||Error!=null||rendering!=Time.frameCount)return;
            rendering=-1;
            var previous=RenderTexture.active;
            bool linear=GL.sRGBWrite;
            try{
                rt.MarkRestoreExpected();
                mapping.m_Luminance=meter.m_Luminance;
                GL.sRGBWrite=true;
                light(rt,color);
                RenderTexture.active=color;
                Read(frames);
                RenderTexture.active=rt;
                GL.sRGBWrite=false;
                GL.Clear(false,true,Color.black);
                GL.PushMatrix();
                try{
                    GL.LoadProjectionMatrix(lens.projectionMatrix);
                    GL.modelview=lens.worldToCameraMatrix;
                    for(int pass=0;pass<3;pass++){
                        if(pass>0)GL.Clear(true,true,Color.black);
                        GL.LoadProjectionMatrix(lens.projectionMatrix);
                        GL.modelview=lens.worldToCameraMatrix;
                        foreach(var draw in actors){
                            if(pass==2){
                                if(draw.scale==0)continue;
                                GL.LoadProjectionMatrix(draw.zoom*lens.projectionMatrix);
                            }
                            ink.SetVector("_Color",new Vector4(draw.id.r,draw.id.g,draw.id.b,1));
                            if(!ink.SetPass(0))throw new Exception("ID shader rejected");
                            Graphics.DrawMeshNow(draw.mesh,draw.body);
                        }
                        Graphics.Blit(rt,color);
                        RenderTexture.active=color;
                        Read(pass==0?instances:pass==1?isolated:atlas);
                        RenderTexture.active=rt;
                    }
                }finally{GL.PopMatrix();}
                if(index%CompareInterval==0)Proof();
                var sm=Singleton<SimulationManager>.instance;
                if(sm.m_referenceFrameIndex!=refIndex||sm.m_referenceTimer!=refTimer)
                    throw new Exception("Render clock changed within a sample");
                clock.WriteLine(FrameInfo);
                last=at;
                index++;
                if(index==1||index%256==0||index==spec.Count){
                    clock.Flush();poses.Flush();models.Flush();
                    Host.Log(spec.Key+" frame="+index+" poses="+totalUses+" tracks="+seen+" last="+FrameInfo);
                }
                if(index==spec.Count){Finished=true;lens.enabled=false;}
            }catch(Exception e){Error=e.ToString();}
            finally{GL.sRGBWrite=linear;RenderTexture.active=previous;}
        }
        internal void Stop(){
            if(stopped)return;
            stopped=true;
            if(lens!=null){lens.enabled=false;lens.targetTexture=null;}
            if(poses!=null)poses.Close();
            if(clock!=null)clock.Close();
            if(models!=null)models.Close();
            if(frames!=null)frames.Close();
            if(instances!=null)instances.Close();
            if(isolated!=null)isolated.Close();
            if(checks!=null)checks.Close();
            if(atlas!=null)atlas.Close();
            if(checkCamera!=null)checkCamera.targetTexture=null;
            if(checkRT!=null){checkRT.Release();Destroy(checkRT);}
            foreach(var item in geometry.Values)if(item!=null)Destroy(item);
            geometry.Clear();
            if(pixels!=null)Destroy(pixels);
            if(ink!=null)Destroy(ink);
            if(rt!=null){rt.Release();Destroy(rt);}
            if(color!=null){color.Release();Destroy(color);}
        }
        private void OnDestroy(){Stop();}
    }
}
