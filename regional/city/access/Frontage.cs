// Optional, private scenario only. Mark borrowed lanes for through traffic.
// Use the game's own connectability test when choosing trip endpoints.
// No change to origin, destination, a returned position or any existing path.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Threading;
using ColossalFramework;
using UnityEngine;
using HarmonyLib;

namespace TidalCity {
    internal static class Frontage {
        const string Owner="tidal.citylab.through-endpoints";
        private sealed class Site {
            internal ushort info,a,b;
            internal int slot;
            internal uint lane;
            internal bool[] walking;
        }
        private static volatile Site[] active;
        private static MethodInfo method,filter,adjacent,transfer;
        private static Harmony api;
        private static int native,changed,queries;
        private static int walkTo,walkFrom,walkTest;
        [ThreadStatic]internal static bool probe;

        public static void Access(NetSegment __instance,NetInfo.LaneType laneTypes,
                                  VehicleInfo.VehicleType vehicleTypes,ref bool requireConnect){
            var sites=active;
            if(sites==null||(laneTypes&NetInfo.LaneType.Vehicle)==0||
               (vehicleTypes&VehicleInfo.VehicleType.Car)==0)return;
            foreach(var at in sites){
                if(__instance.m_infoIndex!=at.info||__instance.m_startNode!=at.a||__instance.m_endNode!=at.b)continue;
                if(probe)Interlocked.Increment(ref queries);
                else{
                    Interlocked.Increment(ref native);
                    if(!requireConnect)Interlocked.Increment(ref changed);
                }
                requireConnect=true;
                return;
            }
        }
        // GetClosestLanePosition is not the only mode-change path. A
        // pedestrian search can transfer to/from a lane on the same segment.
        // Reject just this graph edge. Do not reassign a driver or choose
        // a replacement destination. All other search edges remain native.
        public static void Transfer(NetSegment __instance,int refIndex,
#if CITY_ARRIVAL
                                    VehicleInfo.VehicleCategory vehicleCategories,
#endif
                                    ref int laneIndex,
                                    ref uint laneID,ref bool __result){
            var sites=active;
            if(!__result||sites==null)return;
#if CITY_ARRIVAL
            if(Arrival.Decline(__instance,refIndex,laneIndex,laneID,vehicleCategories)){
                __result=false;laneIndex=-1;laneID=0;
                return;
            }
#endif
            foreach(var at in sites){
                if(__instance.m_infoIndex!=at.info||__instance.m_startNode!=at.a||__instance.m_endNode!=at.b)continue;
                bool from=refIndex==at.slot&&laneIndex>=0&&laneIndex<at.walking.Length&&at.walking[laneIndex];
                bool to=refIndex>=0&&refIndex<at.walking.Length&&at.walking[refIndex]&&laneIndex==at.slot&&laneID==at.lane;
                if(!from&&!to)return;
                if(probe)Interlocked.Increment(ref walkTest);
                else if(from)Interlocked.Increment(ref walkFrom);
                else Interlocked.Increment(ref walkTo);
                __result=false;laneIndex=-1;laneID=0;
                return;
            }
        }
        internal static void CheckEdges(Street street,int state,int tick){
            if(adjacent==null)return;
            var net=Singleton<NetManager>.instance;
            string path=Host.FileAt("edges.csv");
            bool fresh=!File.Exists(path);
            using(var f=new StreamWriter(path,true)){
                if(fresh)f.WriteLine("tick,state,segment,slot,selected,ok,index,id");
                foreach(var link in street.links){
                    var s=net.m_segments.m_buffer[link.id];
                    for(int i=0;i<s.Info.m_lanes.Length;i++){
                        if(!Street.Car(s.Info.m_lanes[i]))continue;
                        int ix;uint id;
                        bool ok=s.GetClosestLane(i,NetInfo.LaneType.Pedestrian,VehicleInfo.VehicleType.Car,
                            VehicleInfo.VehicleCategory.PassengerCar,out ix,out id);
                        f.WriteLine(tick+","+state+","+link.id+","+i+","+(i==link.slot?1:0)+","+(ok?1:0)+","+ix+","+id);
                    }
                }
            }
        }
        internal static void Start(Street street){
            if(street==null||Host.Mode!="Street"||!File.Exists(Host.FileAt("through.txt"))||
               File.Exists(Host.FileAt("shadow.txt")))throw new InvalidOperationException("Lane access scope");
            var list=new List<Site>();
            var net=Singleton<NetManager>.instance;
            foreach(var link in street.links){
                var s=net.m_segments.m_buffer[link.id];
                var template=link.palette[Street.Borrowed];
                if(template.m_lanes[link.slot].m_allowConnect||template==s.Info)
                    throw new Exception("Missing dedicated through template");
                list.Add(new Site{info=checked((ushort)template.m_prefabDataIndex),a=s.m_startNode,b=s.m_endNode,
                    slot=link.slot,lane=link.lane,walking=Array.ConvertAll(template.m_lanes,
                        delegate(NetInfo.Lane l){return (l.m_laneType&NetInfo.LaneType.Pedestrian)!=0;})});
            }
            var pos=typeof(Vector3).MakeByRefType();
            var ix=typeof(int).MakeByRefType();
            var distance=typeof(float).MakeByRefType();
            method=typeof(NetSegment).GetMethod("GetClosestLanePosition",new[]{typeof(Vector3),typeof(NetInfo.LaneType),
                typeof(VehicleInfo.VehicleType),typeof(VehicleInfo.VehicleCategory),typeof(VehicleInfo.VehicleType),
                typeof(bool),pos,ix,distance,pos,ix,distance});
            filter=typeof(Frontage).GetMethod("Access",BindingFlags.Static|BindingFlags.Public);
            if(method==null||filter==null||method.GetParameters()[5].Name!="requireConnect")throw new MissingMethodException("Road endpoint access");
            api=new Harmony(Owner);
            api.Patch(method,prefix:new HarmonyMethod(filter));
            if(File.Exists(Host.FileAt("separate.txt"))){
                adjacent=typeof(NetSegment).GetMethod("GetClosestLane",new[]{typeof(int),typeof(NetInfo.LaneType),
                    typeof(VehicleInfo.VehicleType),typeof(VehicleInfo.VehicleCategory),ix,typeof(uint).MakeByRefType()});
                transfer=typeof(Frontage).GetMethod("Transfer",BindingFlags.Static|BindingFlags.Public);
                if(adjacent==null||transfer==null||adjacent.GetParameters()[0].Name!="refIndex")
                    throw new MissingMethodException("Pedestrian transfer");
#if CITY_ARRIVAL
                if(adjacent.GetParameters()[3].Name!="vehicleCategories")throw new MissingMethodException("Arrival category");
                Arrival.Prepare(street);
#endif
                api.Patch(adjacent,postfix:new HarmonyMethod(transfer));
            }
            active=list.ToArray();
            Admission.Prepare(api,street);
#if CITY_CURB_FREEZE
            Parking.Prepare(api,street);
#endif
            Host.Log("Through-only access enabled for "+active.Length+" private templates");
        }
        internal static void Stop(){
            active=null;
            if(api==null)return;
            try{
#if CITY_CURB_FREEZE
                Parking.Stop(api);
#endif
#if CITY_ARRIVAL
                Arrival.Stop();
#endif
                Admission.Stop(api);
                api.Unpatch(method,filter);
                if(adjacent!=null){
                    api.Unpatch(adjacent,transfer);
                    File.WriteAllText(Host.FileAt("walks.csv"),"to,from,probes\n"+walkTo+","+walkFrom+","+walkTest+"\n");
                }
                File.WriteAllText(Host.FileAt("frontage.csv"),"lookups,required,probe\n"+native+","+changed+","+queries+"\n");
            }catch(Exception e){Host.Log("ERROR closing through access "+e);}
            api=null;
        }
    }
}
