using UnityEngine;
using System;
using System.Collections.Generic;

namespace TidalBarrier {
    // Small opaque colour atlas shared by all the procedural meshes.
    internal sealed class Paint : IDisposable {
        private readonly Dictionary<int,Vector2> colors = new Dictionary<int,Vector2>();
        private readonly Texture2D palette,asphalt;
        private bool dirty;
        internal readonly Material Flat, Lit, Road;
        internal static Color32 RGB(int n) {return new Color32((byte)(n>>16),(byte)(n>>8),(byte)n,255);}
        internal static int Shade(int n,int value) {
            return ((((n>>16)&255)*value/100)<<16)|((((n>>8)&255)*value/100)<<8)|((n&255)*value/100);
        }
        public Paint(){
            palette=new Texture2D(64,64,TextureFormat.RGBA32,false);
            palette.name="Tidal paint palette";
            palette.filterMode=FilterMode.Point;
            palette.wrapMode=TextureWrapMode.Clamp;
            var flat=Shader.Find("Unlit/Texture") ?? Shader.Find("Sprites/Default");
            var lit=Shader.Find("Legacy Shaders/Diffuse") ?? Shader.Find("Diffuse") ?? Shader.Find("Standard");
            if(flat==null && lit==null) throw new Exception("No supported opaque material");
            Flat=new Material(flat!=null?flat:lit) {name="Tidal / signs",mainTexture=palette};
            Lit=new Material(lit!=null?lit:flat) {name="Tidal / structures",mainTexture=palette,color=new Color(.65f,.68f,.72f)};
            if(Lit.HasProperty("_Glossiness")) Lit.SetFloat("_Glossiness",0.12f);
            asphalt=MakeRoad();
            Road=new Material(Lit){name="Tidal / running surface",mainTexture=asphalt,color=new Color(.26f,.27f,.32f)};
        }
        private static Texture2D MakeRoad(){
            // A small repeating aggregate tile, with two softly worn wheel paths.
            const int n=512;
            var tex=new Texture2D(n,n,TextureFormat.RGB24,true);
            var pixels=new Color32[n*n];
            var rand=new System.Random(519);
            for(int j=0;j<n;j++){
                float dist=Mathf.Abs(j/(float)n-.5f);
                float wear=7*Mathf.Exp(-Mathf.Pow((dist-.18f)/.092f,2));
                int row=rand.Next(-2,3);
                for(int i=0;i<n;i++){
                    int a=64+row+rand.Next(-12,13)-(int)wear;
                    pixels[j*n+i]=new Color32((byte)(a-6),(byte)(a+3),(byte)(a+13),255);
                }
            }
            tex.name="Tidal / aggregate";
            tex.SetPixels32(pixels);tex.anisoLevel=4;
            tex.wrapMode=TextureWrapMode.Repeat;
            tex.Apply(true,true);return tex;
        }
        internal Vector2 Get(int rgb) {
            Vector2 v;
            if(colors.TryGetValue(rgb,out v))return v;
            int n=colors.Count;
            if(n>=4096)throw new InvalidOperationException("Palette exhausted");
            int x=n%64,y=n/64;
            palette.SetPixel(x,y,RGB(rgb));
            v=new Vector2((x+.5f)/64,(y+.5f)/64);
            colors.Add(rgb,v);
            dirty=true;
            return v;
        }
        internal void Flush(){if(dirty){palette.Apply(false);dirty=false;}}
        public void Dispose(){
            UnityEngine.Object.Destroy(Lit);
            UnityEngine.Object.Destroy(Flat);
            UnityEngine.Object.Destroy(Road);
            UnityEngine.Object.Destroy(asphalt);
            UnityEngine.Object.Destroy(palette);
        }
    }

    // Local X points along the road. Local Z runs across its four lanes.
    internal sealed class Batch : IDisposable {
        private readonly List<Vector3> positions=new List<Vector3>();
        private readonly List<Vector2> map=new List<Vector2>();
        private readonly List<int> indices=new List<int>();
        private readonly Mesh mesh;
        private readonly Paint paint;
        private readonly bool dynamic;
        internal readonly Transform Root;
        internal Batch(string name,Transform parent, Paint p,bool lit,bool streaming,bool asphalt=false) {
            paint=p;
            dynamic=streaming;
            var go=new GameObject(name);
            Root=go.transform;
            Root.SetParent(parent,false);
            mesh=new Mesh{name=name};
            if(dynamic)mesh.MarkDynamic();
            go.AddComponent<MeshFilter>().sharedMesh=mesh;
            var rend=go.AddComponent<MeshRenderer>();
            rend.sharedMaterial=asphalt?p.Road:lit?p.Lit:p.Flat;
            rend.shadowCastingMode=lit&&!asphalt ? UnityEngine.Rendering.ShadowCastingMode.On:UnityEngine.Rendering.ShadowCastingMode.Off;
            rend.receiveShadows=lit;
        }
        internal void Start(){positions.Clear();map.Clear();indices.Clear();}
        internal void Finish() {
            if(positions.Count>64000)throw new Exception("Too many vertices on "+Root.name+": "+positions.Count);
            mesh.Clear(false);
            mesh.SetVertices(positions);
            mesh.SetUVs(0,map);
            mesh.SetTriangles(indices,0);
            mesh.RecalculateNormals();
            mesh.RecalculateBounds();
            paint.Flush();
            if(!dynamic) {mesh.UploadMeshData(true); Start();positions.TrimExcess(); map.TrimExcess(); indices.TrimExcess();}
        }
        public void Dispose(){UnityEngine.Object.Destroy(mesh);}

        internal void Face(Vector3 a,Vector3 b,Vector3 c,Vector3 d,int color) {
            int i=positions.Count;
            positions.Add(a);positions.Add(b);positions.Add(c);positions.Add(d);
            var uv=paint.Get(color);
            map.Add(uv);map.Add(uv);map.Add(uv);map.Add(uv);
            indices.Add(i);indices.Add(i+1);indices.Add(i+2);
            indices.Add(i+2);indices.Add(i+3);indices.Add(i);
        }
        internal void Plane(float x,float y,float z,float length,float width,int c) {
            float l=length*.5f,w=width*.5f;
            Face(new Vector3(x-l,y,z+w),new Vector3(x+l,y,z+w),new Vector3(x+l,y,z-w),new Vector3(x-l,y,z-w),c);
        }
        internal void Tarmac(float z,float width,float length,float y) {
            Plane(0,y,z,length,width,0xFFFFFF);
            int i=map.Count-4;
            float u=length/12.8f;
            map[i]=new Vector2(0,1);map[i+1]=new Vector2(u,1);
            map[i+2]=new Vector2(u,0);map[i+3]=new Vector2(0,0);
        }
        internal void Line(float ax,float az,float bx,float bz,float y,float width,int c) {
            var delta=new Vector3(bx-ax,0,bz-az).normalized;
            Vector3 a=new Vector3(ax,y,az), b=new Vector3(bx,y,bz),off=new Vector3(-delta.z,0,delta.x)*(.5f*width);
            Face(a+off,b+off,b-off,a-off,c);
        }
        internal void Box(float x,float y,float z,float length,float height,float width,int c) {
            Vector3 center=new Vector3(x,y,z);
            Cuboid(center,Vector3.right*(length*.5f),Vector3.up*(height*.5f),Vector3.forward*(width*.5f),c);
        }
        internal void Beam(float x1,float z1,float x2,float z2,float y,float w,float h,int c) {
            var axis=new Vector3(x2-x1,0,z2-z1)*.5f;
            Cuboid(new Vector3((x1+x2)*.5f,y,(z1+z2)*.5f),axis,Vector3.up*(h*.5f),new Vector3(-axis.z,0,axis.x).normalized*(w*.5f),c);
        }
        internal void Cuboid(Vector3 p,Vector3 x,Vector3 y,Vector3 z,int c) {
            Vector3 a=p-x-y-z,b=p-x+y-z,d=p+x+y-z,e=p+x-y-z;
            Vector3 a2=a+z*2,b2=b+z*2,d2=d+z*2,e2=e+z*2;
            Face(b2,d2,d,b,c);
            Face(a,b,d,e,Paint.Shade(c,85));
            Face(a2,e2,d2,b2,Paint.Shade(c,78));
            Face(e,d,d2,e2,Paint.Shade(c,88));
            Face(a,a2,b2,b,Paint.Shade(c,69));
            Face(a,e,e2,a2,Paint.Shade(c,53));
        }
    }
}
