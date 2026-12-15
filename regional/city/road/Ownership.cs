using System;
using System.IO;
using System.Collections.Generic;
using ColossalFramework;
using UnityEngine;
namespace TidalCity {
    internal sealed partial class Export {
        private StreamWriter ownership,decode;
        private readonly Dictionary<uint,int> interesting=new Dictionary<uint,int>();
        private readonly HashSet<uint> claimed=new HashSet<uint>();
        private int decodeCount;
        private void TraceOwners(){
            var cars=Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
            var people=Singleton<CitizenManager>.instance.m_instances.m_buffer;
            var segments=Singleton<NetManager>.instance.m_segments.m_buffer;
            claimed.Clear();
            for(int i=1;i<cars.Length;i++){
                if(cars[i].m_path==0||(cars[i].m_flags&Vehicle.Flags.Created)==0)continue;
                TraceUnit(cars[i].m_path,"vehicle",i,cars[i].m_pathPositionIndex,(uint)cars[i].m_flags,cars[i].m_targetBuilding,cars[i].GetLastFramePosition());
            }
            for(int i=1;i<people.Length;i++){
                if(people[i].m_path==0||(people[i].m_flags&CitizenInstance.Flags.Created)==0)continue;
                TraceUnit(people[i].m_path,"person",i,people[i].m_pathPositionIndex,(uint)people[i].m_flags,people[i].m_targetBuilding,people[i].GetLastFramePosition());
            }
            for(int i=1;i<segments.Length;i++){
                if(segments[i].m_path>0&&(segments[i].m_flags&NetSegment.Flags.Created)!=0)
                    TraceUnit(segments[i].m_path,"line",i,0,(uint)segments[i].m_flags,0,segments[i].m_middlePosition);
            }
            foreach(var item in interesting)if(!claimed.Contains(item.Key))
                ownership.WriteLine(tick+","+item.Key+","+item.Value+",orphan,0,0,0,0,0,0,0");
            ownership.Flush();
        }
        private void TraceUnit(uint head,string type,int id,int index,uint flags,int target,Vector3 pos){
            var paths=Singleton<PathManager>.instance.m_pathUnits.m_buffer;
            int n=0;
            float distance=float.MaxValue;
            uint p=head;
            while(p>0&&n<256){
                int loc;
                if(interesting.TryGetValue(p,out loc)){
                    claimed.Add(p);
                    foreach(var e in street.links)distance=Math.Min(distance,Vector3.Distance(pos,e.mid));
                    ownership.WriteLine(tick+","+p+","+loc+","+type+","+id+","+head+","+n+","+index+","+flags+","+target+","+F(distance));
                }
                p=paths[p].m_nextPathUnit;n++;
            }
        }
        private void Unknown(uint id,int k,bool success,PathUnit.Position output){
            if((tick>64&&tick%1024!=0)||decodeCount++>=5000)return;
            var p=Singleton<PathManager>.instance.m_pathUnits.m_buffer[id];
            var raw=p.GetPosition(k);
            decode.WriteLine(tick+","+id+","+p.m_pathFindFlags+","+p.m_positionCount+","+p.m_referenceCount+","+p.m_nextPathUnit+","+
                p.m_vehicleTypes+","+p.m_laneTypes+","+k+","+(success?1:0)+","+output.m_segment+","+raw.m_segment+","+raw.m_lane+","+raw.m_offset);
        }
    }
}
