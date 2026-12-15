// Internal metrology only. The engine retains the mesh and framebuffer.
// Record row counts and horizontal extremes, never a texture or model.
using System;
using System.IO;
using System.Globalization;
using UnityEngine;

namespace TidalCity {
    internal static class LowerBand {
        internal static Mesh Calibration(){
            // Use the same built-in one-metre primitive in both passes. The
            // shared mesh belongs to Unity and must not be destroyed.
            Mesh cube=Resources.GetBuiltinResource<Mesh>("Cube.fbx");
            if(cube==null){
                var source=GameObject.CreatePrimitive(PrimitiveType.Cube);
                source.SetActive(false);
                cube=source.GetComponent<MeshFilter>().sharedMesh;
                UnityEngine.Object.Destroy(source);
            }
            if(cube==null||cube.bounds.center.magnitude>.00001f||(cube.bounds.size-Vector3.one).magnitude>.00001f)
                throw new Exception("Missing unit reference");
            return cube;
        }
        private static void Witness(Mesh cube,float y,float width){
            Graphics.DrawMeshNow(cube,Matrix4x4.TRS(new Vector3(0,y,0),Quaternion.identity,new Vector3(width,.5f,.4f)));
        }
        internal static void Measure(Mesh lamp,float scale,int resolution,StreamWriter report){
            var shader=Shader.Find("Unlit/Color")??Shader.Find("Hidden/Internal-Colored");
            if(shader==null||lamp==null||scale<=0)throw new Exception("No lamp or shader");
            var ink=new Material(shader);
            if(ink.HasProperty("_ZWrite"))ink.SetInt("_ZWrite",1);
            if(ink.HasProperty("_SrcBlend"))ink.SetInt("_SrcBlend",1);
            if(ink.HasProperty("_DstBlend"))ink.SetInt("_DstBlend",0);
            var target=new RenderTexture(resolution,resolution,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.Linear);
            var read=new Texture2D(resolution,resolution,TextureFormat.RGB24,false);
            var guide=Calibration();
            var prev=RenderTexture.active;
            bool gamma=GL.sRGBWrite;
            GL.PushMatrix();
            try{
                if(!target.Create())throw new Exception("Band target failed");
                RenderTexture.active=target;
                GL.sRGBWrite=false;
                for(int index=-2;index<25;index++){
                    // Prime the graphics state with two warm-up draws. Check
                    // the calibrated control in the same pass as the target.
                    int ray=index==24?-1:index;
                    GL.Clear(true,true,Color.black);
                    GL.LoadProjectionMatrix(Matrix4x4.Ortho(-1,1,-.5f,1.5f,.01f,40f));
                    GL.modelview=Matrix4x4.TRS(new Vector3(0,0,-12f),Quaternion.identity,new Vector3(1,1,-1));
                    ink.SetVector("_Color",Vector4.one);
                    if(!ink.SetPass(0))throw new Exception("Band shader failed");
                    var body=Matrix4x4.TRS(Vector3.zero,Quaternion.Euler(0,Mathf.Max(0,ray)*7.5f,0),Vector3.one*(ray<0?1f:scale));
                    if(ray<0){
                        Witness(guide,.25f,.4f);
                        Witness(guide,-1.15f,1.6f);
                        Witness(guide,2.05f,1.6f);
                    }else Graphics.DrawMeshNow(lamp,body);
                    read.ReadPixels(new Rect(0,0,resolution,resolution),0,0,false);
                    var buffer=read.GetRawTextureData();
                    int lo=resolution,hi=-1,rows=0,n=0;
                    for(int y=0;y<resolution;y++){
                        bool hit=false;
                        for(int x=0;x<resolution;x++){
                            int i=(y*resolution+x)*3;
                            if(buffer[i]<128)continue;
                            lo=Math.Min(lo,x);hi=Math.Max(hi,x);hit=true;n++;
                        }
                        if(hit)rows++;
                    }
                    if(index<0)continue;
                    report.WriteLine(string.Format(CultureInfo.InvariantCulture,
                        "{0},{1},{2},{3},{4},{5},{6:R}",resolution,ray,lo,hi,rows,n,scale));
                }
            }finally{
                RenderTexture.active=prev;GL.sRGBWrite=gamma;GL.PopMatrix();
                target.Release();
                UnityEngine.Object.Destroy(target);UnityEngine.Object.Destroy(read);
                UnityEngine.Object.Destroy(ink);
            }
        }
    }
}
