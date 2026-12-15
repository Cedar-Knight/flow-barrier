// Fixed-time, independent of sensor input and of the success of a reversal.
// Use only pre-existing, unmodified, signalised junctions in the private scene.
// The same call schedule can also run without a lane change.
using System;
using System.Collections.Generic;
using System.IO;
using ColossalFramework;
using TrafficManager.Manager.Impl;
using TrafficManager.TrafficLight.Impl;
using Light=RoadBaseAI.TrafficLightState;

namespace TidalCity {
    internal sealed class Ends : IDisposable {
        const int Start=256,Clear=96,Run=320,Walk=160;
        private sealed class Junction {
            internal ushort node,approach;
            internal ushort[] arms;
            internal bool owned;
        }
        private readonly Junction[] nodes=new Junction[2];
        private readonly TrafficLightSimulationManager manager=TrafficLightSimulationManager.Instance;
        private readonly StreamWriter journal;
        private bool disposed;
        internal Ends(Street street){
            var net=Singleton<NetManager>.instance;
            for(int side=0;side<2;side++){
                ushort node=street.nodes[side==0?0:street.nodes.Length-1];
                ushort arm=street.links[side==0?0:street.links.Length-1].id;
                var data=net.m_nodes.m_buffer[node];
                var mask=NetNode.Flags.Created|NetNode.Flags.Junction|NetNode.Flags.TrafficLights;
                if((data.m_flags&NetNode.Flags.TrafficLights)==0){
                    if((data.m_flags&NetNode.Flags.Created)==0||manager.HasSimulation(node))
                        throw new Exception("Unverified junction "+node);
                    Host.Log("Unsignalised end untouched "+node);
                    continue;
                }
                if((data.m_flags&mask)!=mask||manager.HasSimulation(node))
                    throw new Exception("Expected an ordinary pre-existing traffic light at "+node);
                var connections=new List<ushort>();
                for(int i=0;i<8;i++){
                    ushort s=data.GetSegment(i);
                    if(s==0)continue;
                    if(!(net.m_segments.m_buffer[s].Info.m_netAI is RoadBaseAI))throw new Exception("Mixed signal arm");
                    connections.Add(s);
                }
                if(!connections.Contains(arm)||connections.Count<3||connections.Count>5)throw new Exception("Unexpected junction");
                // Keep the same physical calendar if the loan direction flips.
                connections.Remove(arm);
                connections.Sort();
                if((side==1)!=File.Exists(Host.FileAt("reverse.txt")))connections.Insert(0,arm);else connections.Add(arm);
                nodes[side]=new Junction{node=node,approach=arm,arms=connections.ToArray()};
            }
            if(nodes[0]==null&&nodes[1]==null)throw new Exception("No existing signal on this corridor");
            journal=new StreamWriter(Host.FileAt("junctions.csv"));
            journal.WriteLine("tick,node,side,approach,arm,order,degree,cycle,permitted,vehicles,pedestrians,heads,changed");
        }
        internal void Step(int tick){
            if(tick<Start)return;
            for(int i=0;i<2;i++){
                var j=nodes[i];
                if(j==null)continue;
                if(!j.owned){
                    if(manager.HasSimulation(j.node)||!manager.SetUpManualTrafficLight(j.node))
                        throw new Exception("Could not acquire existing junction "+j.node);
                    j.owned=true;
                    Host.Log("Manual signal "+j.node+" arms="+j.arms.Length+" at="+tick);
                }
                if(!manager.HasManualSimulation(j.node))throw new Exception("Signal ownership changed "+j.node);
                int green=j.arms.Length*(Run+Clear);
                int cycle=green+Walk+Clear;
                int k=(tick-Start)%cycle;
                int which=k<green&&k%(Run+Clear)>=Clear?k/(Run+Clear):-1;
                Light crossing=k>=green+Clear?Light.Green:Light.Red;
                for(int a=0;a<j.arms.Length;a++){
                    ushort arm=j.arms[a];
                    var lights=CustomSegmentLightsManager.Instance.GetSegmentLights(j.node,arm);
                    if(lights==null)throw new Exception("Missing manual signal head "+j.node+"/"+arm);
                    Light desired=a==which?Light.Green:Light.Red;
                    int heads=0;
                    bool changed=false;
                    if(!lights.ManualPedestrianMode){
                        lights.ManualPedestrianMode=true;changed=true;
                    }
                    if(lights.PedestrianLightState.HasValue&&lights.PedestrianLightState.Value!=crossing){
                        lights.PedestrianLightState=crossing;changed=true;
                    }
                    foreach(var type in lights.VehicleTypes){
                        var control=lights.GetCustomLight(type);
                        if(control==null)throw new Exception("Missing vehicle signal group");
                        heads++;
                        if(control.LightMain!=desired||control.LightLeft!=desired||control.LightRight!=desired){
                            control.SetStates(desired,desired,desired,false);changed=true;
                        }
                        if(control.LightMain!=desired||control.LightLeft!=desired||control.LightRight!=desired)
                            throw new Exception("Vehicle signal readback");
                    }
                    if(heads==0)throw new Exception("Empty vehicle signal");
                    var pedestrian=lights.PedestrianLightState;
                    if(pedestrian.HasValue&&pedestrian.Value!=crossing)
                        throw new Exception("Pedestrian signal readback");
                    if(changed||tick%32==0)lights.UpdateVisuals();
                    if(tick%8==0||changed)journal.WriteLine(tick+","+j.node+","+i+","+j.approach+","+arm+","+a+","+
                        j.arms.Length+","+cycle+","+(which<0?0:j.arms[which])+","+(desired==Light.Green?1:0)+","+
                        (!pedestrian.HasValue?-1:pedestrian.Value==Light.Green?1:0)+","+heads+","+(changed?1:0));
                }
            }
            if(tick%512==0)journal.Flush();
        }
        public void Dispose(){
            if(disposed)return;
            disposed=true;
            foreach(var j in nodes)if(j!=null&&j.owned){
                try{
                    if(!manager.HasManualSimulation(j.node))throw new Exception("Manual signal missing at release");
                    manager.RemoveNodeFromSimulation(j.node,false,false);
                    if(manager.HasSimulation(j.node)||
                        (Singleton<NetManager>.instance.m_nodes.m_buffer[j.node].m_flags&NetNode.Flags.TrafficLights)==0)
                        throw new Exception("Traffic lights were not restored");
                    Host.Log("Released manual signal "+j.node);
                }catch(Exception e){Host.Log("ERROR signal release "+e);}
            }
            journal.Dispose();
        }
    }
}
