#if CITY_ARRIVAL
using System;
using System.IO;
using System.Threading;
using System.Collections.Generic;
using ColossalFramework;

namespace TidalCity {
    // The route search expands backwards. The pedestrian-to-vehicle step
    // on this side creates the arrival transfer from slot 5 to sidewalk 1.
    // Only the separate departure test also restricts the other search direction.
    internal static class Arrival {
        private struct Site {
            internal ushort a,b,info;
            internal uint lane,walk;
        }
        private static volatile Site[] set;
        private static int declined,probes;
#if CITY_DEPARTURE
        private static int departures,departureTests;
#endif
        internal static void Prepare(Street street){
            if(!File.Exists(Host.FileAt("arrivals.txt"))||!File.Exists(Host.FileAt("channel.txt"))||
               !File.Exists(Host.FileAt("separate.txt"))||File.Exists(Host.FileAt("curb-freeze.txt")))
                throw new Exception("Unexpected curb policy");
#if CITY_DEPARTURE
            if(File.ReadAllText(Host.FileAt("departures.txt")).Trim()!="walk-out-v1")throw new Exception("Departure profile");
#endif
            var map=new List<Site>();
            var net=Singleton<NetManager>.instance;
            foreach(var link in street.links){
                var s=net.m_segments.m_buffer[link.id];
                for(int i=1;i<=3;i++){
                    var n=link.palette[i];
                    if(link.slot!=7||n==s.Info||n.m_lanes.Length<=7||!Street.Car(n.m_lanes[5])||
                       (n.m_lanes[1].m_laneType&NetInfo.LaneType.Pedestrian)==0||link.all[5]==0||link.all[1]==0)
                        throw new Exception("Unexpected surface access");
                    map.Add(new Site{a=s.m_startNode,b=s.m_endNode,
                        info=checked((ushort)n.m_prefabDataIndex),lane=link.all[5],walk=link.all[1]});
                }
            }
            if(map.Count!=12)throw new Exception("Expected four surveyed links");
            set=map.ToArray();
        }
        internal static bool Decline(NetSegment s,int from,int to,uint lane,VehicleInfo.VehicleCategory categories){
            if((categories&VehicleInfo.VehicleCategory.PassengerCar)==0)return false;
#if CITY_DEPARTURE
            bool leaving=from==5&&to==1;
            if(!leaving&&(from!=1||to!=5))return false;
#else
            if(from!=1||to!=5)return false;
#endif
            var list=set;
            if(list==null)return false;
            foreach(var v in list){
                if(v.info!=s.m_infoIndex||v.a!=s.m_startNode||v.b!=s.m_endNode)continue;
#if CITY_DEPARTURE
                if(leaving){
                    if(v.walk!=lane)continue;
                    if(Frontage.probe)Interlocked.Increment(ref departureTests);
                    else Interlocked.Increment(ref departures);
                    return true;
                }
#endif
                if(v.lane!=lane)continue;
                if(Frontage.probe)Interlocked.Increment(ref probes);
                else Interlocked.Increment(ref declined);
                return true;
            }
            return false;
        }
        // Sample both search directions for both sides of every tested link.
        internal static void Inspect(Street street,int state,int tick){
            var net=Singleton<NetManager>.instance;
            string path=Host.FileAt("arrivals.csv");
            bool fresh=!File.Exists(path);
            bool was=Frontage.probe;
            Frontage.probe=true;
            try{
#if CITY_DEPARTURE
                using(var exits=new StreamWriter(Host.FileAt("departures.csv"),true))
#endif
                using(var log=new StreamWriter(path,true)){
#if CITY_DEPARTURE
                    if(fresh)exits.WriteLine("tick,state,segment,ok,to,lane,blocked,tests");
#endif
                    if(fresh)log.WriteLine("tick,state,segment,from,ok,to,lane,blocked,tests");
                    foreach(var e in street.links){
                        var s=net.m_segments.m_buffer[e.id];
                        foreach(int from in new[]{0,1,4,5}){
                            int ix;uint lane;
                            var mask=from<2?NetInfo.LaneType.Vehicle:NetInfo.LaneType.Pedestrian;
                            bool ok=s.GetClosestLane(from,mask,VehicleInfo.VehicleType.Car,
                                VehicleInfo.VehicleCategory.PassengerCar,out ix,out lane);
#if CITY_DEPARTURE
                            if(from==5)exits.WriteLine(tick+","+state+","+e.id+","+(ok?1:0)+","+ix+","+lane+","+
                                Interlocked.CompareExchange(ref departures,0,0)+","+Interlocked.CompareExchange(ref departureTests,0,0));
#endif
                            log.WriteLine(tick+","+state+","+e.id+","+from+","+(ok?1:0)+","+ix+","+lane+","+
                                Interlocked.CompareExchange(ref declined,0,0)+","+Interlocked.CompareExchange(ref probes,0,0));
                        }
                    }
                }
            }finally{Frontage.probe=was;}
        }
        internal static void Stop(){
            set=null;
#if CITY_DEPARTURE
            File.WriteAllText(Host.FileAt("departures-stopped.csv"),"blocked,tests\n"+departures+","+departureTests+"\n");
#endif
            File.WriteAllText(Host.FileAt("arrivals-stopped.csv"),"blocked,tests\n"+declined+","+probes+"\n");
        }
    }
}
#endif
