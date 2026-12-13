// Additional passive sample on the built-in scenario. Only reads network and vehicle state.
using System;
using System.IO;
using ColossalFramework;
using UnityEngine;

namespace TidalStudy {
    public sealed partial class Driver {
        private const ushort Junction = 12489;
        private static readonly ushort[] Arms = {103,10430,15853,26249,26386};
        private const uint Boundary = 4096;
        private const uint LastWatch = Boundary+16384;

        private void WatchJunction() {
            try {
                uint now=Singleton<SimulationManager>.instance.m_currentFrameIndex;
                var net=Singleton<NetManager>.instance;
                if(samples==0) {
                    first=now;
                    DumpRoads(net);
                    census=new StreamWriter(FileAt("phases.csv"));
                    census.WriteLine("frame,segment,light_flag,state,active_cars,tracked_cars,selected");
                    trace=new StreamWriter(FileAt("cars.csv"));
                    trace.WriteLine("frame,id,segment,lane,speed100,origin,destination,path");
                    Log("Junction "+Junction+" frame "+first+" stride "+Stride);
                } else if(now-last!=Stride) throw new Exception("Missing watch tick");
                last=now;
                uint t=now-first;
                samples++;
                if(t<Boundary) return;
                var vs=Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
                var ps=Singleton<PathManager>.instance.m_pathUnits.m_buffer;
                int active=0,tracked=0,selected=0;
                for(int i=1;i<vs.Length;i++) {
                    var v=vs[i];
                    if((v.m_flags & Vehicle.Flags.Spawned)==0 || v.m_leadingVehicle!=0 ||
                        v.Info==null || (v.Info.m_vehicleType & VehicleInfo.VehicleType.Car)==0) continue;
                    active++;
                    if(v.m_path==0 || v.m_pathPositionIndex==255) continue;
                    PathUnit.Position pos;
                    if(!ps[v.m_path].GetPosition(v.m_pathPositionIndex>>1,out pos) || pos.m_segment==0) continue;
                    tracked++;
                    if(Array.IndexOf(Arms,pos.m_segment)<0) continue;
                    selected++;
                    int speed=Mathf.RoundToInt(100*v.GetLastFrameVelocity().magnitude);
                    trace.WriteLine(t+","+i+","+pos.m_segment+","+pos.m_lane+","+speed+","+
                        v.m_sourceBuilding+","+v.m_targetBuilding+","+v.m_path);
                }
                var flags=net.m_nodes.m_buffer[Junction].m_flags;
                bool lights=(flags & NetNode.Flags.TrafficLights)!=0;
                if((flags & (NetNode.Flags.Junction|NetNode.Flags.Created))!=
                    (NetNode.Flags.Junction|NetNode.Flags.Created)) throw new Exception("Changed junction");
                foreach(ushort roadId in Arms) {
                    var seg=net.m_segments.m_buffer[roadId];
                    if((seg.m_flags & NetSegment.Flags.Created)==0 || seg.Info==null ||
                       seg.Info.name!="Medium Road" ||
                       ((seg.m_startNode==Junction)==(seg.m_endNode==Junction)))
                        throw new Exception("Changed link "+roadId);
                    string state="none";
                    if(lights) {
                        RoadBaseAI.TrafficLightState vehicle,pedestrian;
                        // Pass a local copy. No changes to the installed traffic lights.
                        RoadBaseAI.GetTrafficLightState(Junction,ref seg,now-((uint)Junction>>7),
                                                         out vehicle,out pedestrian);
                        state=vehicle.ToString();
                    }
                    census.WriteLine(t+","+roadId+","+(lights?1:0)+","+state+","+active+","+tracked+","+selected);
                }
                if(t%1024==0) {
                    Log("Watch "+t+" selected "+selected+" signal "+lights);
                    census.Flush();
                    trace.Flush();
                }
                if(t>=LastWatch) {
                    Log("COMPLETE watch "+t);
                    finished=true;
                }
            } catch(Exception ex) { Log("FAILED watch "+ex); finished=true; }
            finally { busy=false; }
        }
    }
}
