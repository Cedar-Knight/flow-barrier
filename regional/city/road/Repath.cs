using System;
using System.IO;
using System.Collections.Generic;
using ColossalFramework;
using UnityEngine;

namespace TidalCity {
    internal sealed partial class Export {
        private StreamWriter repaths;
        private bool repath,shadow,moving,verifyTarget,stable;
        private struct Approach {
            public int tick;
            public uint id,path,target;
            public Vector3 position;
        }
        private Approach[] approaches;
        private uint[] lastObserved;
        private int[] heldSince;
        private struct Request {
            public int when;
            public ushort car,model,source,target;
            public uint before,identity;
            public uint goal;
            public float distance,advance;
        }
        private readonly List<Request> requests=new List<Request>();
        private readonly HashSet<uint> called=new HashSet<uint>();
        private void OpenRepairs(){
            repath=File.Exists(Host.FileAt("repath.txt"));
            shadow=File.Exists(Host.FileAt("shadow.txt"));
            var setting=File.ReadAllText(Host.FileAt("eligibility.txt")).Trim();
            stable=setting=="Stable";
            verifyTarget=setting=="Verified"||setting=="Civil"||stable;
            moving=setting=="Moving"||verifyTarget;
            int n=Singleton<VehicleManager>.instance.m_vehicles.m_buffer.Length;
            lastObserved=new uint[n];heldSince=new int[n];
            approaches=new Approach[n];
            repaths=Open("reroutes");
            repaths.WriteLine("tick,action,requested,vehicle,identity,same,model,distance,source,target,original,current,flags,new_source,new_target,ready,failed,still_uses,block,speed,tracked_age,ai_target,current_ai_target,advance");
        }
        private static uint Goal(ushort id,Vehicle vehicle){
            // Passenger cars may have no m_targetBuilding on the vehicle.
            // Ask the original AI for its target, without changing that target.
            return vehicle.Info.m_vehicleAI.GetTargetID(id,ref vehicle).RawData;
        }
        private bool UsesStrip(uint path,int index){
            var paths=Singleton<PathManager>.instance.m_pathUnits.m_buffer;
            for(int h=0;h<256&&path!=0;h++){
                int k;
                if(interesting.TryGetValue(path,out k)&&(h>0||k>index))return true;
                path=paths[path].m_nextPathUnit;
            }
            return false;
        }
        private void Record(Request q,string action){
            var v=Singleton<VehicleManager>.instance.m_vehicles.m_buffer[q.car];
            bool same=generation[q.car]==q.identity&&v.m_infoIndex==q.model&&(v.m_flags&Vehicle.Flags.Spawned)!=0;
            byte flags=v.m_path==0?(byte)0:Singleton<PathManager>.instance.m_pathUnits.m_buffer[v.m_path].m_pathFindFlags;
            // The scan of all retained paths precedes follow-up records. Do not
            // interpret the initial request as a completed routing decision.
            int uses=(action=="CHECK"&&same&&v.m_path!=0&&UsesStrip(v.m_path,-1))?1:0;
            repaths.WriteLine(tick+","+action+","+q.when+","+q.car+","+q.identity+","+(same?1:0)+","+q.model+","+
                F(q.distance)+","+q.source+","+q.target+","+q.before+","+v.m_path+","+(uint)v.m_flags+","+
                v.m_sourceBuilding+","+v.m_targetBuilding+","+((flags&PathUnit.FLAG_READY)!=0?1:0)+","+
                ((flags&PathUnit.FLAG_FAILED)!=0?1:0)+","+uses+","+v.m_blockCounter+","+
                F(v.GetLastFrameData().m_velocity.magnitude)+","+(tick-heldSince[q.car])+","+
                q.goal+","+(same?Goal(q.car,v):0)+","+F(q.advance));
        }
        private void FollowRepairs(){
            for(int i=1;i<generation.Length;i++){
                if(lastObserved[i]!=generation[i]){
                    lastObserved[i]=generation[i];heldSince[i]=tick;
                }
            }
            for(int j=requests.Count-1;j>=0;j--){
                var q=requests[j];
                Record(q,"CHECK");
                if(tick-q.when>=256)requests.RemoveAt(j);
            }
        }
        private void Redirect(){
            if(!shadow&&(!repath||state==Street.Base||state==Street.Borrowed||first))return;
            var cars=Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
            int sent=0;
            for(ushort i=1;i<cars.Length&&sent<64;i++){
                var v=cars[i];
                if(stable&&(v.m_flags&(Vehicle.Flags.Congestion|Vehicle.Flags.Stopped|Vehicle.Flags.Arriving))!=0)continue;
                if(generation[i]==0||tick-heldSince[i]<256||called.Contains(generation[i])||v.m_leadingVehicle!=0||v.m_cargoParent!=0||
                   v.m_path==0||v.m_pathPositionIndex==255||v.m_transportLine!=0||v.Info==null||
                   v.m_blockCounter!=0||(moving?v.GetLastFrameData().m_velocity.sqrMagnitude<.01f:(v.m_flags&Vehicle.Flags.Congestion)!=0)||
                   !(v.Info.m_vehicleAI is CarAI)||
                   (v.m_flags&(Vehicle.Flags.Spawned|Vehicle.Flags.Created|Vehicle.Flags.Deleted|Vehicle.Flags.WaitingPath|
                                Vehicle.Flags.Parking|Vehicle.Flags.WaitingTarget))!=(Vehicle.Flags.Spawned|Vehicle.Flags.Created))continue;
                if(!UsesStrip(v.m_path,(v.m_pathPositionIndex>>1)+1))continue;
                // No special-service vehicle is asked to reroute. This also
                // excludes their trips back to the depot with the siren off.
                if(v.Info.m_class==null||(v.m_flags&(Vehicle.Flags.Emergency1|Vehicle.Flags.Emergency2))!=0)continue;
                switch(v.Info.m_class.m_service){
                    case ItemClass.Service.HealthCare:
                    case ItemClass.Service.PoliceDepartment:
                    case ItemClass.Service.FireDepartment:
                    case ItemClass.Service.Disaster:continue;
                }
                float d=float.MaxValue;
                foreach(var e in street.links)foreach(var pt in e.witness)
                    d=Math.Min(d,Vector3.Distance(pt,v.GetLastFramePosition()));
                if(d<150)continue;
                uint target=Goal(i,v);
                var prior=approaches[i];
                var now=v.GetLastFramePosition();
                approaches[i]=new Approach{tick=tick,id=generation[i],path=v.m_path,target=target,position=now};
                float advance=(tick-prior.tick==128&&prior.id==generation[i])?Vector3.Distance(now,prior.position):0;
                // Never infer that an empty or changing target can be safely
                // replanned. Two distinct calls, positive progress and the same
                // upstream booking are required in the stricter policy.
                if(verifyTarget&&(target==0||target!=prior.target||prior.path!=v.m_path||advance<8))continue;
                var q=new Request{when=tick,car=i,model=v.m_infoIndex,source=v.m_sourceBuilding,target=v.m_targetBuilding,
                                  before=v.m_path,identity=generation[i],distance=d,goal=target,advance=advance};
                Record(q,shadow?"SHADOW":"REQUEST");
                // The game's AI owns the vehicle, its destination and route.
                // Never delete an actor or modify a path buffer to force clearance.
                if(!shadow)v.Info.m_vehicleAI.InvalidatePath(i,ref cars[i],i,ref cars[i]);
                sent++;called.Add(q.identity);requests.Add(q);
            }
            if(sent>0)Host.Log((shadow?"Eligibility only":"Native upstream repath")+" tick="+tick+" requests="+sent);
            repaths.Flush();
        }
    }
}
