using UnityEngine;
using ColossalFramework;

namespace TidalCity {
    internal abstract class TrafficLayer : IRenderableManager {
        public abstract void EndOverlay(RenderManager.CameraInfo info);
        public string GetName(){return "Tidal / "+GetType().Name;}
        public DrawCallData GetDrawCallData(){return new DrawCallData();}
        public void CheckReferences(){}
        public void InitRenderData(){}
        public void BeginRendering(RenderManager.CameraInfo info){}
        public void EndRendering(RenderManager.CameraInfo info){}
        public void BeginOverlay(RenderManager.CameraInfo info){}
        public void UndergroundOverlay(RenderManager.CameraInfo info){}
        public bool CalculateGroupData(int a,int b,int c,ref int d,ref int e,ref int f,ref RenderGroup.VertexArrays g){return false;}
        public void PopulateGroupData(int a,int b,int c,ref int d,ref int e,Vector3 f,RenderGroup.MeshData g,
            ref Vector3 h,ref Vector3 i,ref float j,ref float k,ref bool l){}
    }
}
