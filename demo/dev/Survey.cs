#if SURVEY
using System;
using System.IO;
using ColossalFramework;
using ColossalFramework.UI;
using UnityEngine;
namespace TidalShow {
    public sealed partial class Host {
        private int frames;
        private void BeginShow() {
            var sm=Singleton<SimulationManager>.instance;
            sm.SimulationPaused=true;
            var tm=Singleton<TerrainManager>.instance;
            var cc=ToolsModifierControl.cameraController;
            Log("Camera "+cc.m_currentPosition+" "+cc.m_currentAngle+" "+cc.m_currentSize+" "+cc.m_camera.transform.position+" "+cc.m_camera.transform.eulerAngles);
            var am=Singleton<GameAreaManager>.instance;
            using(var f=new StreamWriter(FileAt("terrain.csv"))) {
                f.WriteLine("x,z,h,w,tile");
                for(int z=-1920;z<=1920;z+=16)for(int x=-1920;x<=1920;x+=16) {
                    var p=new Vector3(x,0,z);
                    f.WriteLine(x+","+z+","+Mathf.RoundToInt(10*tm.SampleRawHeightSmooth(p))+","+Mathf.RoundToInt(10*tm.SampleRawHeightSmoothWithWater(p,false,0))+","+(am.PointOutOfArea(p)?0:1));
                }
            }
            using(var f=new StreamWriter(FileAt("objects.csv"))) {
                f.WriteLine("kind,x,y,z,h,width");
                var b=Singleton<BuildingManager>.instance.m_buildings.m_buffer;
                for(int i=1;i<b.Length;i++) if((b[i].m_flags&Building.Flags.Created)!=0 && b[i].Info!=null){
                    var p=b[i].m_position;var size=b[i].Info.m_generatedInfo.m_size;
                    f.WriteLine("B,"+Mathf.RoundToInt(p.x)+","+Mathf.RoundToInt(p.y)+","+Mathf.RoundToInt(p.z)+","+Mathf.RoundToInt(size.y)+","+Mathf.RoundToInt(Mathf.Max(size.z,size.x)));
                }
                var n=Singleton<NetManager>.instance.m_nodes.m_buffer;
                for(int i=1;i<n.Length;i++) if((n[i].m_flags&NetNode.Flags.Created)!=0 && n[i].Info!=null){
                    var p=n[i].m_position;
                    f.WriteLine("N,"+Mathf.RoundToInt(p.x)+","+Mathf.RoundToInt(p.y)+","+Mathf.RoundToInt(p.z)+",0,"+Mathf.RoundToInt(n[i].Info.m_halfWidth));
                }
            }
            for(uint i=0; i<PrefabCollection<NetInfo>.LoadedCount();i++){
                var r=PrefabCollection<NetInfo>.GetLoaded(i);
                if(r==null || !r.name.ToLower().Contains("ramp")) continue;
                string lanes="";
                foreach(var a in r.m_lanes)lanes+=a.m_position+"/"+a.m_verticalOffset+" ";
                Log(r.name+" half="+r.m_halfWidth+" surface="+r.m_surfaceLevel+" clip="+r.m_clipTerrain+" lanes "+lanes);
            }
            foreach(var c in Camera.allCameras)Log("cam "+c.name+" depth="+c.depth+" mask="+c.cullingMask+" fov="+c.fieldOfView+" pos="+c.transform.position+" near="+c.nearClipPlane);
            Log("Flags main "+Camera.main.name+" resolution="+Screen.width+"x"+Screen.height+" hr="+sm.m_currentDayTimeHour+" night="+sm.m_isNightTime);
        }
        private void ShowStep() {
            frames++;
            var cc=ToolsModifierControl.cameraController;
            if(frames==35){ StartCoroutine(Capture("map")); }
            if(frames==50){UIView.Show(false);cc.m_freeCamera=true;CameraController.m_disableCollision=true;cc.m_unlimitedCamera=true;cc.DisableFocusEffects();}
            if(frames>=50) {
                cc.SetOverrideModeOn(new Vector3(0,110,0),new Vector2(0,55),240f);
            }
            if(frames==160) {
                Log("overwrite Camera "+cc.m_currentPosition+" "+cc.m_currentAngle+" "+cc.m_currentSize+" "+cc.m_camera.transform.position+" "+cc.m_camera.transform.eulerAngles);
                StartCoroutine(Capture("center"));
            }
            if(frames>190)Quit();
        }
        private void EndShow(){}
        private void DrawScreen() {}
    }
}
#endif
