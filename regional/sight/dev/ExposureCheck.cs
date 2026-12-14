#if SHOW_TEST
using System;
using System.IO;
using ColossalFramework;
using UnityEngine;

namespace TidalSight {
    // This writer only exists in the test build. Sampling happens after the
    // RGB packet is queued. It has no method that can return an observation.
    internal sealed class ExposureCheck : IDisposable {
        private readonly StreamWriter output;
        internal ExposureCheck(int site){
            output=new StreamWriter(Host.FileAt("evaluation-"+site+".csv"),false);
            output.WriteLine("round,frame,time,vehicle,x,y,z,heading");
        }
        private static string F(float x){return x.ToString("R",Host.Inv);}
        internal void Record(int round,int frame,double t){
            var sm=Singleton<SimulationManager>.instance;
            var reference=sm.m_referenceFrameIndex;
            var timer=sm.m_referenceTimer;
            var buffer=Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
            string stamp=round+","+frame+","+t.ToString("R",Host.Inv)+",";
            // Include a sentinel for each sampling instant, even on an empty road.
            output.WriteLine(stamp+"0,0,0,0,0");
            for(int i=1;i<buffer.Length;i++){
                if((buffer[i].m_flags&(Vehicle.Flags.Created|Vehicle.Flags.Spawned|Vehicle.Flags.Deleted))!=
                   (Vehicle.Flags.Created|Vehicle.Flags.Spawned))continue;
                Vector3 latest=buffer[i].GetLastFramePosition()-Stage.Origin;
                if(Math.Abs(latest.x)>160||Math.Abs(latest.z-Stage.Middle(1))>32||Math.Abs(latest.y)>30)continue;
                Vector3 p;
                Quaternion q;
                buffer[i].GetSmoothPosition((ushort)i,out p,out q);
                p-=Stage.Origin;
                p.z-=Stage.Middle(1);
                if(Math.Abs(p.x)>87||Math.Abs(p.z)>12||Math.Abs(p.y)>3)continue;
                Vector3 direction=q*Vector3.forward;
                output.WriteLine(stamp+i+","+F(p.x)+","+F(p.y)+","+F(p.z)+","+F(direction.x));
            }
            if(sm.m_referenceFrameIndex!=reference||sm.m_referenceTimer!=timer)
                throw new Exception("Evaluation clock changed during same-frame sampling");
            if(frame%64==0)output.Flush();
        }
        public void Dispose(){output.Dispose();}
    }
}
#endif
