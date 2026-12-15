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
        }
        private static volatile Site[] active;
        private static MethodInfo method,filter;
        private static Harmony api;
        private static int native,changed,queries;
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
                list.Add(new Site{info=checked((ushort)template.m_prefabDataIndex),a=s.m_startNode,b=s.m_endNode});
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
            active=list.ToArray();
            Host.Log("Through-only access enabled for "+active.Length+" private templates");
        }
        internal static void Stop(){
            active=null;
            if(api==null)return;
            try{
                api.Unpatch(method,filter);
                File.WriteAllText(Host.FileAt("frontage.csv"),"lookups,required,probe\n"+native+","+changed+","+queries+"\n");
            }catch(Exception e){Host.Log("ERROR closing through access "+e);}
            api=null;
        }
    }
}
