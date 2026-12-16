#if CITY_GRADE
// Cross section of the game's active Medium Road template at its midpoint.
// A series of horizontal clipping planes yields top height per sample.
// No mesh, texture, asset or render target is saved.
using System;
using System.IO;
using System.Collections.Generic;
using System.Globalization;
using UnityEngine;
using ColossalFramework;

namespace TidalCity {
    internal static class TemplateLevel {
        private static readonly CultureInfo Inv=CultureInfo.InvariantCulture;
        internal static void Test(){
            NetManager net=Singleton<NetManager>.instance;
            var source=net.m_segments.m_buffer[Fixtures.Segments[0]].Info;
            var tested=new List<Mesh>();
            var mapped=new List<Mesh>();
            using(var meta=new StreamWriter(Host.FileAt("template.csv"))){
                meta.WriteLine("segment,template,part,reverse,source,mapped,half_width,pavement,surface,slot6,slot7,position6,position7");
                foreach(ushort id in Fixtures.Segments){
                    var seg=net.m_segments.m_buffer[id];
                    var info=seg.Info;
                    if(info!=source||info.name!="Medium Road")throw new Exception("Template changed");
                    for(int j=0;j<info.m_segments.Length;j++){
                        var part=info.m_segments[j];
                        bool turn;
                        if(!part.CheckFlags(seg.m_flags,seg.m_flags2,out turn))continue;
                        if(part.m_mesh!=null&&!tested.Contains(part.m_mesh))tested.Add(part.m_mesh);
                        if(part.m_segmentMesh!=null&&!mapped.Contains(part.m_segmentMesh))mapped.Add(part.m_segmentMesh);
                        var a=info.m_lanes[6];var b=info.m_lanes[7];
                        meta.WriteLine(string.Format(Inv,"{0},{1},{2},{3},{4},{5},{6:R},{7:R},{8:R},{9:R},{10:R},{11:R},{12:R}",
                            id,info.name,j,turn?1:0,tested.IndexOf(part.m_mesh),mapped.IndexOf(part.m_segmentMesh),
                            info.m_halfWidth,info.m_pavementWidth,info.m_surfaceLevel,
                            a.m_verticalOffset,b.m_verticalOffset,a.m_position,b.m_position));
                    }
                }
            }
            using(var f=new StreamWriter(Host.FileAt("samples-y.csv"))){
                f.WriteLine("object,column,readable,points,lower_mm,upper_mm");
                Surface(tested,"template",f);
                Surface(mapped,"built",f);
            }
            var cube=LowerBand.Calibration();
            using(var target=new StreamWriter(Host.FileAt("crossfalls.csv"))){
                target.WriteLine("resolution,object,column,offset_m,low_mm,median_mm,high_mm,hit");
                int projection=-1;
                foreach(int resolution in new int[]{512,1024}){
                    projection=Read(new List<Mesh>{cube},"control",resolution,target,projection);
                    if(tested.Count>0)Read(tested,"template",resolution,target,projection);
                    if(mapped.Count>0)Read(mapped,"built",resolution,target,projection);
                }
            }
            Host.Log("Template height probes source="+tested.Count+" built="+mapped.Count);
        }
        // Independent intersection at 5 cross-section stations, if the original
        // mesh was loaded as readable. Only heights leave the render thread.
        private static void Surface(List<Mesh> parts,string name,StreamWriter file){
            var zSamples=new float[]{-.1875f,-.0625f,0f,.0625f,.1875f};
            int count=125*zSamples.Length;
            float[] surface=new float[count];
            for(int i=0;i<count;i++)surface[i]=float.NegativeInfinity;
            bool available=parts.Count>0;
            foreach(var part in parts){
                if(part==null||!part.isReadable){available=false;break;}
                var v=part.vertices;
                var tri=part.triangles;
                for(int i=0;i<tri.Length;i+=3){
                    var a=v[tri[i]];var b=v[tri[i+1]];var c=v[tri[i+2]];
                    if(Mathf.Min(a.z,Mathf.Min(b.z,c.z))>.1875f||Mathf.Max(a.z,Mathf.Max(b.z,c.z))<-.1875f)continue;
                    var u=b-a;var w=c-a;
                    double den=(double)u.x*w.z-(double)u.z*w.x;
                    if(Math.Abs(den)<1e-9)continue;
                    for(int k=0;k<count;k++){
                        double x=(k/5-62)*.125-a.x,z=zSamples[k%5]-a.z;
                        double s=(x*w.z-z*w.x)/den;
                        double t=(z*u.x-x*u.z)/den;
                        if(s< -1e-7||t< -1e-7||s+t>1.0000001)continue;
                        float y=(float)(a.y+s*u.y+t*w.y);
                        surface[k]=Mathf.Max(surface[k],y);
                    }
                }
            }
            for(int j=-62;j<=62;j++){
                int hits=0;float lo=1000f,hi=-1000f;
                if(available)for(int k=0;k<5;k++){
                    float y=surface[(j+62)*5+k];
                    if(float.IsInfinity(y))continue;
                    hits++;lo=Mathf.Min(lo,y);hi=Mathf.Max(hi,y);
                }
                string levels=hits>0?(lo*1000).ToString("F3",Inv)+","+(hi*1000).ToString("F3",Inv):",";
                file.WriteLine(name+","+j+","+(available?1:0)+","+hits+","+levels);
            }
        }
        // DrawMeshNow may replace GL.modelview. Put the rotation in each
        // object's model matrix. Select a projection using only the reference.
        private static void Draw(List<Mesh> parts,bool control,Material ink,Texture2D read,
                                 int n,int h,int mm,int variant){
            float sign=(variant&1)==0?1f:-1f;
            float side=(variant&2)==0?1f:-1f;
            float far=(variant&4)==0?12f:2f;
            float near=(variant&4)==0?.01f:-2f;
            var offset=new Vector3(0,0,sign*(far+.001f*mm));
            var model=Matrix4x4.TRS(offset,Quaternion.Euler(-sign*90f,0,0),new Vector3(1,1,side));
            GL.Clear(true,true,Color.black);
            GL.LoadProjectionMatrix(Matrix4x4.Ortho(-8,8,-.25f,.25f,near,far));
            GL.modelview=Matrix4x4.identity;
            ink.SetVector("_Color",Vector4.one);
            if(!ink.SetPass(0))throw new Exception("No surface shader");
            if(control){
                for(int band=-1;band<=1;band++){
                    var body=Matrix4x4.TRS(new Vector3(band*5,band*.3f-.1f,0),Quaternion.identity,new Vector3(5,.2f,2));
                    Graphics.DrawMeshNow(parts[0],model*body);
                }
            }else{
                foreach(var part in parts)Graphics.DrawMeshNow(part,model);
            }
            read.ReadPixels(new Rect(0,0,n,h),0,0,false);
        }
        private static int Select(List<Mesh> parts,Material ink,Texture2D read,int n,int h){
            using(var report=new StreamWriter(Host.FileAt("alignment.csv"))){
                report.WriteLine("variant,cut_mm,mask,expected");
                for(int test=0;test<8;test++){
                    bool pass=true;
                    foreach(int mm in new int[]{-315,-305,-295,-5,5,295,305}){
                        Draw(parts,true,ink,read,n,h,mm,test);
                        int mask=0;
                        var rgb=read.GetRawTextureData();
                        for(int band=-1;band<=1;band++){
                            int at=n*h/2+n/2+band*5*n/16;
                            if(rgb[3*at]>127)mask|=1<<(1+band);
                        }
                        int expected=mm< -300?7:mm<0?6:mm<300?4:0;
                        report.WriteLine(test+","+mm+","+mask+","+expected);
                        pass&=mask==expected;
                    }
                    if(pass)return test;
                }
                throw new Exception("No calibrated surface projection");
            }
        }
        private static int Read(List<Mesh> parts,string kind,int n,StreamWriter report,int projection){
            var shader=Shader.Find("Unlit/Color")??Shader.Find("Hidden/Internal-Colored");
            if(shader==null)throw new Exception("Unlit surface missing");
            int h=n/32;
            var ink=new Material(shader);
            if(ink.HasProperty("_ZWrite"))ink.SetInt("_ZWrite",1);
            if(ink.HasProperty("_SrcBlend"))ink.SetInt("_SrcBlend",1);
            if(ink.HasProperty("_DstBlend"))ink.SetInt("_DstBlend",0);
            var target=new RenderTexture(n,h,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.Linear);
            var read=new Texture2D(n,h,TextureFormat.RGB24,false);
            int[] heights=new int[n*h];
            for(int k=0;k<heights.Length;k++)heights[k]=-9999;
            var previous=RenderTexture.active;
            bool state=GL.sRGBWrite;
            GL.PushMatrix();
            try{
                if(!target.Create())throw new Exception("Missing surface framebuffer");
                RenderTexture.active=target;GL.sRGBWrite=false;
                if(projection<0)projection=Select(parts,ink,read,n,h);
                // Looking down the Y axis. The 500 mm strip lies near Z=0.
                // Half-step sampling avoids coincident faces on round dimensions.
                for(int mm=-505;mm<=505;mm+=10){
                    Draw(parts,kind=="control",ink,read,n,h,mm,projection);
                    var rgb=read.GetRawTextureData();
                    for(int i=0;i<n*h;i++)if(rgb[3*i]>127)heights[i]=mm+5;
                }
                // Save only aggregated height estimates and hit counts at
                // 125 mm intervals. No triangle or material data is exported.
                int half=n/512;
                int[] column=new int[h*half*2];
                for(int j=-62;j<=62;j++){
                    int centre=n/2+j*(n/128);
                    int hits=0;
                    for(int u=centre-half;u<centre+half;u++)for(int v=0;v<h;v++){
                        int y=heights[v*n+u];
                        if(y!=-9999)column[hits++]=y;
                    }
                    Array.Sort(column,0,hits);
                    string level=hits>0?column[0]+","+column[hits/2]+","+column[hits-1]:",,";
                    report.WriteLine(n+","+kind+","+j+","+(.125f*j).ToString("R",Inv)+","+level+","+hits);
                }
                return projection;
            }finally{
                RenderTexture.active=previous;GL.sRGBWrite=state;GL.PopMatrix();
                target.Release();UnityEngine.Object.Destroy(target);
                UnityEngine.Object.Destroy(read);UnityEngine.Object.Destroy(ink);
            }
        }
    }
}
#endif
