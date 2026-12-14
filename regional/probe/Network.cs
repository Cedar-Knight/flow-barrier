using System;
using System.Collections.Generic;
using System.IO;
using System.Globalization;
using ColossalFramework;
using UnityEngine;
using TrafficManager.API;

namespace TidalProbe {
    internal sealed partial class Export {
        private static readonly CultureInfo Inv=CultureInfo.InvariantCulture;
        private static string F(float v){return v.ToString("F4",Inv);}
        private static string V(Vector3 v){return F(v.x)+","+F(v.y)+","+F(v.z);}
        private static StreamWriter Open(string file){
            return new StreamWriter(Host.FileAt(file+".csv"),false,new System.Text.UTF8Encoding(false),1024*128);
        }
        private List<ushort> signals=new List<ushort>();
        private void Network(string suffix) {
            var net=Singleton<NetManager>.instance;
            var routing=Implementations.ManagerFactory.RoutingManager;
            var next=routing.LaneEndForwardRoutings;
            var seenNodes=new HashSet<ushort>();
            int laneCount=0,turnCount=0;
            using(var nodes=Open("nodes"+suffix))
            using(var links=Open("segments"+suffix))
            using(var lanes=Open("lanes"+suffix))
            using(var turns=Open("turns"+suffix)) {
                nodes.WriteLine("node,x,y,z,lights,junction,limit,flags");
                links.WriteLine("segment,a,b,length,road,invert,restricted,flags,ax,ay,az,bx,by,bz");
                lanes.WriteLine("id,segment,slot,a,b,length,speed,width,lateral,passenger,kind,category,direction,arrows,first,last,tags,routed,px,py,pz,qx,qy,qz,rx,ry,rz,sx,sy,sz");
                turns.WriteLine("lane,node,target,to_segment,type,distance,group");
                for(int i=1;i<net.m_segments.m_buffer.Length;i++){
                    var seg=net.m_segments.m_buffer[i];
                    if((seg.m_flags&(NetSegment.Flags.Created|NetSegment.Flags.Deleted))!=NetSegment.Flags.Created||seg.Info==null)continue;
                    bool invert=(seg.m_flags&NetSegment.Flags.Invert)!=0, emitted=false;
                    uint id=seg.m_lanes;
                    for(int j=0;j<seg.Info.m_lanes.Length;j++){
                        if(id==0)break;
                        uint current=id;
                        var lane=net.m_lanes.m_buffer[current];
                        id=lane.m_nextLane;
                        var info=seg.Info.m_lanes[j];
                        if((info.m_vehicleType&VehicleInfo.VehicleType.Car)==0||
                           (info.m_laneType&(NetInfo.LaneType.Vehicle|NetInfo.LaneType.TransportVehicle))==0)continue;
                        if(lane.m_segment!=i)throw new Exception("Lane owner mismatch");
                        if(!emitted){
                            emitted=true;
                            var avoid=seg.m_flags&(NetSegment.Flags.CarBan|NetSegment.Flags.HeavyBan|NetSegment.Flags.Collapsed|
                                NetSegment.Flags.Flooded|NetSegment.Flags.YieldStart|NetSegment.Flags.YieldEnd|NetSegment.Flags.CombustionBan);
                            links.WriteLine(i+","+seg.m_startNode+","+seg.m_endNode+","+F(seg.m_averageLength)+","+
                                seg.Info.name.Replace(',',' ')+","+(invert?1:0)+","+(uint)avoid+","+(uint)seg.m_flags+","+
                                V(seg.m_startDirection)+","+V(seg.m_endDirection));
                            foreach(ushort n in new ushort[]{seg.m_startNode,seg.m_endNode}){
                                if(!seenNodes.Add(n))continue;
                                var node=net.m_nodes.m_buffer[n];
                                var flags=node.m_flags;
                                bool light=(flags&NetNode.Flags.TrafficLights)!=0;
                                if(light&&suffix=="")signals.Add(n);
                                var special=flags&(NetNode.Flags.LevelCrossing|NetNode.Flags.Transition|NetNode.Flags.Outside|
                                     NetNode.Flags.End|NetNode.Flags.ForbidLaneConnection|NetNode.Flags.Disabled|NetNode.Flags.Collapsed);
                                nodes.WriteLine(n+","+V(node.m_position)+","+(light?1:0)+","+
                                    ((flags&NetNode.Flags.Junction)!=0?1:0)+","+(uint)special+","+(uint)flags);
                            }
                        }
                        var d=info.m_finalDirection;
                        var bits=d&NetInfo.Direction.Both;
                        if(bits!=NetInfo.Direction.Backward&&bits!=NetInfo.Direction.Forward)
                            throw new Exception("Ambiguous direction "+bits+" on "+i+"/"+j);
                        bool rev=(bits==NetInfo.Direction.Backward)!=invert;
                        ushort a=rev?seg.m_endNode:seg.m_startNode;
                        ushort b=rev?seg.m_startNode:seg.m_endNode;
                        var route=next[routing.GetLaneEndRoutingIndex(current,rev)];
                        int k=0;
                        if(route.transitions!=null)foreach(var to in route.transitions){
                            if(to.laneId==0)continue;
                            turns.WriteLine(current+","+b+","+to.laneId+","+to.segmentId+","+to.type+","+to.distance+","+(int)to.group);
                            k++;turnCount++;
                        }
                        var arrow=(NetLane.Flags)lane.m_flags&NetLane.Flags.LeftForwardRight;
                        var curve=lane.m_bezier;
                        bool car=info.CheckType(NetInfo.LaneType.Vehicle,VehicleInfo.VehicleType.Car,VehicleInfo.VehicleCategory.PassengerCar);
                        lanes.WriteLine(current+","+i+","+j+","+a+","+b+","+F(lane.m_length)+","+F(info.m_speedLimit)+","+
                            F(info.m_width)+","+F(info.m_position)+","+(car?1:0)+","+(uint)info.m_laneType+","+
                            (ulong)info.vehicleCategory+","+(int)d+","+(int)arrow+","+lane.m_firstTarget+","+lane.m_lastTarget+","+
                            (uint)lane.m_flags+","+k+","+(rev?V(curve.d)+","+V(curve.c)+","+V(curve.b)+","+V(curve.a):
                            V(curve.a)+","+V(curve.b)+","+V(curve.c)+","+V(curve.d)));
                        laneCount++;
                    }
                }
            }
            Host.Log("Network "+suffix+" nodes="+seenNodes.Count+" lanes="+laneCount+" transitions="+turnCount);
            if(laneCount==0||turnCount==0)throw new Exception("No usable network data");
        }

        private void Signals(int tick,uint frame){
            var net=Singleton<NetManager>.instance;
            foreach(var n in signals){
                var node=net.m_nodes.m_buffer[n];
                for(int j=0;j<8;j++){
                    ushort link=node.GetSegment(j);
                    if(link==0)continue;
                    var seg=net.m_segments.m_buffer[link];
                    if(!(seg.Info.m_netAI is RoadBaseAI))continue;
                    RoadBaseAI.TrafficLightState v,p;
                    RoadBaseAI.GetTrafficLightState(n,ref seg,frame-((uint)n>>7),out v,out p);
                    phases.WriteLine(tick+","+n+","+link+","+v);
                }
            }
        }
    }
}
