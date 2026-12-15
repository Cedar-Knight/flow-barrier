// In-memory variants of one installed network. Never edit the shared road prefab,
// its lane array, or any player save. All simulation writes are confined to the
// IDs listed in street.txt in the dedicated disposable scenario.
using System;
using System.IO;
using System.Collections.Generic;
using ColossalFramework;
using TrafficManager.API;
using UnityEngine;

namespace TidalCity {
    internal sealed class Street {
        internal const int Base=0, Withdrawn=1, Reserved=2, Borrowed=3;
        internal readonly Link[] links;
        internal readonly ushort[] nodes;
        internal readonly int requestAt,holdFor,missingAt;
        internal readonly bool inject,laneRefresh;
        internal sealed class Link {
            public ushort id,original;
            public byte slot;
            public uint lane;
            public bool invert,towardsEnd;
            public NetInfo[] palette;
            public uint[] all;
            public Vector3[] witness;
            public Vector3 mid;
        }
        private static uint[] Chain(ushort id){
            var net=Singleton<NetManager>.instance;
            var segment=net.m_segments.m_buffer[id];
            uint k=segment.m_lanes;
            var lanes=new uint[segment.Info.m_lanes.Length];
            for(int j=0;j<lanes.Length;j++){
                if(k==0||net.m_lanes.m_buffer[k].m_segment!=id)throw new Exception("Broken lane list "+id);
                lanes[j]=k;
                k=net.m_lanes.m_buffer[k].m_nextLane;
            }
            if(k!=0)throw new Exception("Unexpected lane at end");
            return lanes;
        }
        internal static bool Forward(NetInfo.Lane lane,bool invert){
            var f=lane.m_finalDirection&NetInfo.Direction.Both;
            if(f!=NetInfo.Direction.Forward&&f!=NetInfo.Direction.Backward)throw new Exception("Ambiguous lane direction");
            return (f==NetInfo.Direction.Forward)!=invert;
        }
        internal static bool Car(NetInfo.Lane l){
            return (l.m_laneType&NetInfo.LaneType.Vehicle)!=0 && (l.m_vehicleType&VehicleInfo.VehicleType.Car)!=0;
        }
        private static ushort[] IDs(string row){
            return Array.ConvertAll(row.Split(' '),delegate(string x){return ushort.Parse(x);});
        }
        private static NetInfo Variant(NetInfo source,int slot,int state){
            var item=(GameObject)UnityEngine.Object.Instantiate(source.gameObject);
            item.name="TidalCity_"+source.name.Replace(" ","_")+"_"+slot+"_"+state;
            var n=item.GetComponent<NetInfo>();
            if(n==null||n==source)throw new Exception("Shared net template");
            n.m_prefabInitialized=false;
            n.m_prefabDataIndex=-1;
            n.m_lanes=new NetInfo.Lane[source.m_lanes.Length];
            // The game computes similar-lane indices on initialization. Every
            // lane descriptor must therefore be private, even the untouched ones.
            var fields=typeof(NetInfo.Lane).GetFields(System.Reflection.BindingFlags.Public|System.Reflection.BindingFlags.Instance);
            for(int j=0;j<n.m_lanes.Length;j++){
                var v=n.m_lanes[j]=new NetInfo.Lane();
                foreach(var f in fields)f.SetValue(v,f.GetValue(source.m_lanes[j]));
            }
            var lane=n.m_lanes[slot];
            // A test of the game's own endpoint flag. Its effect is audited
            // with both kinds of lane-position search and actual journeys.
            if(state==Borrowed&&File.Exists(Host.FileAt("through.txt")))lane.m_allowConnect=false;
            if(state==Reserved||state==Borrowed){
                lane.m_direction=lane.m_direction==NetInfo.Direction.Forward?NetInfo.Direction.Backward:NetInfo.Direction.Forward;
            }
            if(state!=Borrowed){
                lane.m_laneType=NetInfo.LaneType.None;
                lane.m_vehicleType=VehicleInfo.VehicleType.None;
                lane.m_stopType=VehicleInfo.VehicleType.None;
            }
            lane.m_finalDirection=lane.m_direction;
            return n;
        }
        internal Street(){
            string[] spec=File.ReadAllLines(Host.FileAt("street.txt"));
            ushort[] ids=IDs(spec[0]);
            nodes=IDs(spec[1]);requestAt=int.Parse(spec[2]);holdFor=int.Parse(spec[3]);missingAt=int.Parse(spec[4]);
            inject=missingAt>=0;
            laneRefresh=File.Exists(Host.FileAt("refresh.txt"));
            if(laneRefresh&&(ids.Length!=4||!(spec[0]=="35778 5620 35006 2739"||spec[0]=="2739 35006 5620 35778")))
                throw new InvalidOperationException("No curb survey on this street");
            if(ids.Length<2||ids.Length>6||nodes.Length!=ids.Length+1||requestAt<128||holdFor<128||
               new HashSet<ushort>(nodes).Count!=nodes.Length)throw new Exception("Bad street");
            var net=Singleton<NetManager>.instance;
            var variants=new Dictionary<string,NetInfo[]>();
            var additions=new List<NetInfo>();
            links=new Link[ids.Length];
            for(int j=0;j<ids.Length;j++){
                ushort id=ids[j];
                var seg=net.m_segments.m_buffer[id];
                var src=seg.Info;
                if(src==null||src.name!="Medium Road"||
                   (seg.m_flags&(NetSegment.Flags.Created|NetSegment.Flags.Deleted|NetSegment.Flags.Flooded|NetSegment.Flags.Collapsed))!=NetSegment.Flags.Created)
                    throw new Exception("Only intact original Medium Roads are eligible "+id);
                bool natural=seg.m_startNode==nodes[j]&&seg.m_endNode==nodes[j+1];
                if(!natural && !(seg.m_startNode==nodes[j+1]&&seg.m_endNode==nodes[j]))throw new Exception("Node mismatch "+id);
                if(j>0){
                    var node=net.m_nodes.m_buffer[nodes[j]];
                    int degree=0;
                    for(int h=0;h<8;h++)if(node.GetSegment(h)!=0)degree++;
                    if(degree!=2||(node.m_flags&(NetNode.Flags.Junction|NetNode.Flags.TrafficLights|NetNode.Flags.Transition))!=0)
                        throw new Exception("Internal branch");
                }
                bool invert=(seg.m_flags&NetSegment.Flags.Invert)!=0;
                int slot=-1,dir=0,other=0;
                float best=1000;
                var lanes=Chain(id);
                for(int q=0;q<src.m_lanes.Length;q++){
                    var l=src.m_lanes[q];
                    if(!Car(l))continue;
                    if(Forward(l,invert)==natural){dir++;continue;}
                    other++;
                    if(Math.Abs(l.m_position)<best){best=Math.Abs(l.m_position);slot=q;}
                }
                if(slot<0||dir!=2||other!=2||Math.Abs(best-4.5f)>.1f)throw new Exception("Unexpected cross-section");
                string key=seg.m_infoIndex+"_"+slot;
                NetInfo[] family;
                if(!variants.TryGetValue(key,out family)){
                    family=new NetInfo[4];family[0]=src;
                    for(int k=1;k<4;k++){family[k]=Variant(src,slot,k);additions.Add(family[k]);}
                    variants.Add(key,family);
                }
                var w=new Vector3[17];var physical=net.m_lanes.m_buffer[lanes[slot]];
                for(int h=0;h<w.Length;h++)w[h]=physical.CalculatePosition(h/16f);
                links[j]=new Link{id=id,original=seg.m_infoIndex,slot=(byte)slot,lane=lanes[slot],invert=invert,
                    towardsEnd=natural,all=lanes,palette=family,witness=w,mid=seg.m_middlePosition};
                Host.Log("Survey street "+id+" slot="+slot+" lane="+lanes[slot]+" invert="+invert+" natural="+natural);
            }
            foreach(var item in additions){
                if(PrefabCollection<NetInfo>.LoadedExists(item.name))throw new Exception("Duplicate template");
                PrefabCollection<NetInfo>.InitializePrefabs("TidalCityPrivate",item,null);
                if(!item.m_prefabInitialized)item.InitializePrefab();
            }
            PrefabCollection<NetInfo>.BindPrefabs();
            foreach(var item in additions){
                int idx=item.m_prefabDataIndex;
                Host.Log("Variant "+item.name+" key="+idx+" counts="+item.m_forwardVehicleLaneCount+"/"+item.m_backwardVehicleLaneCount);
                if(idx<0||idx>=65535||PrefabCollection<NetInfo>.GetPrefab((uint)idx)!=item)throw new Exception("Unregistered variant");
            }
            foreach(var e in links){
                for(int k=0;k<4;k++){
                    var lane=e.palette[k].m_lanes[e.slot];
                    if(Car(lane)!=(k==0||k==3)||Forward(lane,e.invert)!=(k>=2?e.towardsEnd:!e.towardsEnd))
                        throw new Exception("Variant direction or admission mismatch "+k);
                }
            }
            Verify(Base);
        }
        internal void Verify(int state){
            var net=Singleton<NetManager>.instance;
            foreach(var e in links){
                var seg=net.m_segments.m_buffer[e.id];
                if(seg.Info!=e.palette[state]||((seg.m_flags&NetSegment.Flags.Invert)!=0)!=e.invert)
                    throw new Exception("Wrong segment variant "+e.id);
                var chain=Chain(e.id);
                if(chain.Length!=e.all.Length)throw new Exception("Lane count changed");
                for(int i=0;i<chain.Length;i++)if(chain[i]!=e.all[i])throw new Exception("Lane identity lost");
                for(int i=0;i<e.witness.Length;i++)if((net.m_lanes.m_buffer[e.lane].CalculatePosition(i/16f)-e.witness[i]).sqrMagnitude>.0025f)
                    throw new Exception("Physical lane moved "+e.id);
            }
        }
        internal void Access(int state,int tick){
#if CITY_CURB
            Frontage.probe=true;
            try{
            Frontage.CheckEdges(this,state,tick);
#endif
            var net=Singleton<NetManager>.instance;
            string path=Host.FileAt("access.csv");
            bool fresh=!File.Exists(path);
            using(var file=new StreamWriter(path,true)){
                if(fresh)file.WriteLine("tick,state,segment,slot,allow,require,sample,lateral,ok,index_a,index_b");
                foreach(var e in links){
                    var segment=net.m_segments.m_buffer[e.id];
                    bool allow=segment.Info.m_lanes[e.slot].m_allowConnect;
                    var cross=Vector3.Cross(Vector3.up,e.witness[16]-e.witness[0]).normalized;
                    for(int i=4;i<16;i+=4){
                        // Include the lane centre plus curbside queries on
                        // both edges, expressed relative to the borrowed lane.
                        for(int k=-20;k<=20;k+=4)for(int r=0;r<2;r++){
                            Vector3 a,b; int j,l; float p,q;
                            bool ok=segment.GetClosestLanePosition(e.witness[i]+k*cross,NetInfo.LaneType.Vehicle,
                                VehicleInfo.VehicleType.Car,VehicleInfo.VehicleCategory.PassengerCar,
                                VehicleInfo.VehicleType.None,r==1,out a,out j,out p,out b,out l,out q);
                            file.WriteLine(tick+","+state+","+e.id+","+e.slot+","+(allow?1:0)+","+r+","+i+","+k+","+(ok?1:0)+","+j+","+l);
                        }
                    }
                }
            }
#if CITY_CURB
            }finally{Frontage.probe=false;}
#endif
        }
        internal void Apply(int was,int next){
            if(Host.Mode!="Street"||File.Exists(Host.FileAt("shadow.txt"))||Singleton<SimulationManager>.instance.m_metaData.m_CityName!=Host.Name)
                throw new Exception("Out of scope road write");
            if(Math.Abs(was-next)!=1)throw new Exception("Invalid transition");
            Verify(was);
            var net=Singleton<NetManager>.instance;
            var routing=Implementations.ManagerFactory.RoutingManager;
            // Sim thread only. Fence pending searches before changing any route data.
            Singleton<PathManager>.instance.WaitForAllPaths();
            foreach(var e in links)net.m_segments.m_buffer[e.id].Info=e.palette[next];
            foreach(var e in links){
                net.m_segments.m_buffer[e.id].UpdateLanes(e.id,false);
                // The broad segment rebuild also tells the game to re-evaluate
                // parked vehicles. No geometry or curb changes in this test.
                if(laneRefresh){
                    net.UpdateSegmentFlags(e.id);
                    net.UpdateSegmentRenderer(e.id,true);
                    net.UpdateSegmentColors(e.id);
                }else net.UpdateSegment(e.id);
            }
            foreach(var node in nodes){
                if(laneRefresh){
                    net.m_nodes.m_buffer[node].UpdateLaneConnection(node);
                    net.UpdateNodeFlags(node);
                    net.UpdateNodeRenderer(node,true);
                    net.UpdateNodeColors(node);
                }else net.UpdateNode(node);
                for(int i=0;i<8;i++){
                    ushort id=net.m_nodes.m_buffer[node].GetSegment(i);
                    if(id!=0)routing.RequestRecalculation(id,true);
                }
            }
            Verify(next);
        }
    }

    public sealed partial class Host {
        internal static Street Current;
        internal void PrepareStreet(){if(Mode=="Street")Current=new Street();}
    }
}
