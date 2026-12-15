// Optional matched dry condition. Set instance values in the dedicated
// scenario only. Never touch player options, global weather settings, clock
// or random number generator. Save pre-clamp and observed values per tick.
using System;
using System.IO;
using ColossalFramework;

namespace TidalCity {
    internal sealed partial class Export {
        private StreamWriter conditions;
        private float[] weatherBefore;
        private int adjusted;
        partial void PrimeConditions(){
            if(tick==-1024){
                StartConditions();
                if(conditions!=null)InitialFleet();
            }
            SetConditions();
        }
        private void InitialFleet(){
            var sm=Singleton<SimulationManager>.instance;
            var vehicles=Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
            uint now=sm.m_currentFrameIndex;
            using(var f=Open("initial")){
                f.WriteLine("frame,id,model,flags,source,target,x,y,z,vx,vy,vz,path,pos");
                for(int i=1;i<vehicles.Length;i++){
                    var v=vehicles[i];
                    if((v.m_flags&Vehicle.Flags.Spawned)==0)continue;
                    var data=v.GetLastFrameData();
                    f.WriteLine(now+","+i+","+v.m_infoIndex+","+(uint)v.m_flags+","+v.m_sourceBuilding+","+
                        v.m_targetBuilding+","+V(data.m_position)+","+V(data.m_velocity)+","+v.m_path+","+v.m_pathPositionIndex);
                }
            }
            if(now!=sm.m_currentFrameIndex)throw new Exception("Initial fleet changed during sample");
            Host.Log("Initial fleet before warmup frame="+now);
        }
        private static float[] Values(WeatherManager w){
            return new float[]{w.m_currentRain,w.m_currentFog,w.m_currentCloud,w.m_groundWetness,
                w.m_targetRain,w.m_targetFog,w.m_targetCloud};
        }
        private void StartConditions(){
            var path=Host.FileAt("weather.txt");
            if(!File.Exists(path))return;
            if(File.ReadAllText(path).Trim()!="dry-v1"||Host.Current==null||Host.Mode!="Street"||
               Singleton<SimulationManager>.instance.m_metaData.m_CityName!=Host.Name)
                throw new Exception("Weather scope");
            weatherBefore=Values(Singleton<WeatherManager>.instance);
            conditions=Open("weather");
            conditions.WriteLine("tick,rain,fog,cloud,wet,planned_rain,planned_fog,planned_cloud,corrected,after_rain,after_fog,after_cloud,after_wet");
            Host.Log("Matched weather active");
        }
        private static bool NonZero(float f){
            if(float.IsInfinity(f)||float.IsNaN(f))throw new Exception("Unknown weather");
            return f!=0f;
        }
        partial void SetConditions(){
            if(conditions==null)return;
            var w=Singleton<WeatherManager>.instance;
            var raw=Values(w);
            bool drift=false;
            foreach(float f in raw)drift|=NonZero(f);
            if(drift)adjusted++;
            w.m_targetRain=0;w.m_targetFog=0;w.m_targetCloud=0;
            w.m_currentRain=0;w.m_currentFog=0;w.m_currentCloud=0;w.m_groundWetness=0;
            foreach(float f in Values(w))if(NonZero(f))throw new Exception("Weather refused");
            conditions.Write(tick);
            foreach(float f in raw){conditions.Write(',');conditions.Write(f.ToString("R",Inv));}
            conditions.WriteLine(","+(drift?1:0)+","+F(w.m_currentRain)+","+F(w.m_currentFog)+","+F(w.m_currentCloud)+","+F(w.m_groundWetness));
            if(tick%512==0)conditions.Flush();
        }
        private void EndConditions(){
            if(conditions==null)return;
            var w=Singleton<WeatherManager>.instance;
            w.m_currentRain=weatherBefore[0];w.m_currentFog=weatherBefore[1];w.m_currentCloud=weatherBefore[2];
            w.m_groundWetness=weatherBefore[3];
            w.m_targetRain=weatherBefore[4];w.m_targetFog=weatherBefore[5];w.m_targetCloud=weatherBefore[6];
            var after=Values(w);
            for(int k=0;k<after.Length;k++)if(after[k]!=weatherBefore[k])throw new Exception("Weather restoration");
            conditions.Dispose();
            conditions=null;
            Host.Log("Matched weather restored corrections="+adjusted);
        }
    }
}
