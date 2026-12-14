using System;
using System.IO;
using System.Collections.Generic;
using ColossalFramework;
using UnityEngine;

namespace TidalProbe {
    internal sealed partial class Export : ISimulationManager {
        private readonly ThreadProfiler profiler=new ThreadProfiler();
        public string GetName(){return "Tidal / passive network observations";}
        public ThreadProfiler GetSimulationProfiler(){return profiler;}
        public void EarlyUpdateData(){}
        public void UpdateData(SimulationManager.UpdateMode mode){}
        public void LateUpdateData(SimulationManager.UpdateMode mode){}
        public void GetData(FastList<ColossalFramework.IO.IDataContainer> data){}
        internal volatile bool Finished;
        private readonly object gate=new object();
        private StreamWriter phases,life,census,lastState;
        private struct Endpoint {
            public ushort target;
            public int targetDistance;
            public Vector3 position;
            public uint path;
            public byte block;
        }
        private Endpoint[] endpoints;
        private void RecordLast(int slot,int frame,string why){
            Endpoint v=endpoints[slot];
            lastState.WriteLine(generation[slot]+","+frame+","+why+","+v.target+","+v.targetDistance+","+
                v.path+","+v.block+","+V(v.position));
        }
        private BinaryWriter frames;
        private readonly int duration;
        private int tick=-1025;
        private uint lastFrame;
        private uint[] generation;
        private ushort[] models;
        private uint serial;
        private long records;
        private HashSet<ushort> fleet=new HashSet<ushort>();
        internal Export(int duration){this.duration=duration;}
        internal void Stop(){
            lock(gate){
                Finished=true;
                if(frames!=null){frames.Close();frames=null;}
                if(life!=null){life.Dispose();life=null;}
                if(lastState!=null){lastState.Dispose();lastState=null;}
                if(phases!=null){phases.Dispose();phases=null;}
                if(census!=null){census.Dispose();census=null;}
            }
        }
        public void SimulationStep(int subStep){
            if(Finished||subStep<=0)return;
            lock(gate){
                if(Finished)return;
                try{
                    var sm=Singleton<SimulationManager>.instance;
                    var now=sm.m_currentFrameIndex;
                    if(lastFrame==now)return;
                    if(lastFrame!=0 && now-lastFrame!=1)throw new Exception("Simulation gap");
                    if(sm.m_metaData.m_CityName!=Host.Name||sm.m_metaData.m_updateMode!=SimulationManager.UpdateMode.NewGameFromScenario)
                        throw new Exception("Scenario changed");
                    lastFrame=now;
                    if(++tick<0)return;
                    if(tick==0){
                        Network("");
                        int size=Singleton<VehicleManager>.instance.m_vehicles.m_buffer.Length;
                        generation=new uint[size];
                        models=new ushort[size];
                        endpoints=new Endpoint[size];
                        lastState=Open("terminals");
                        lastState.WriteLine("identity,last_tick,status,target,distance10,path,block,x,y,z");
                        life=Open("life");
                        life.WriteLine("tick,identity,id,kind,model,from_building,to_building,path");
                        phases=Open("signals");
                        phases.WriteLine("tick,node,segment,state");
                        census=Open("census");
                        census.WriteLine("tick,game_frame,population,vehicles,tracked,stationary,seen");
                        frames=new BinaryWriter(new BufferedStream(new FileStream(Host.FileAt("cars.bin"),
                            FileMode.CreateNew,FileAccess.Write,FileShare.Read),1024*1024));
                    }
                    bool sample=tick%8==0;
                    var vs=Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
                    var ps=Singleton<PathManager>.instance.m_pathUnits.m_buffer;
                    var buildings=Singleton<BuildingManager>.instance.m_buildings.m_buffer;
                    int seen=0,valid=0,stopped=0;
                    for(int i=1;i<vs.Length;i++){
                        var flags=vs[i].m_flags;
                        bool active=(flags&Vehicle.Flags.Spawned)!=0 && vs[i].m_leadingVehicle==0 && vs[i].m_cargoParent==0 &&
                            vs[i].Info!=null && (vs[i].Info.m_vehicleType&VehicleInfo.VehicleType.Car)!=0;
                        if(generation[i]!=0&&(!active||models[i]!=vs[i].m_infoIndex)){
                            RecordLast(i,tick-1,active?"replaced":(flags&Vehicle.Flags.Created)!=0?"untracked":"released");
                            life.WriteLine(tick+","+generation[i]+","+i+",exit,"+models[i]+",0,0,0");
                            generation[i]=0;
                        }
                        if(!active)continue;
                        if(generation[i]==0){
                            generation[i]=++serial;
                            models[i]=vs[i].m_infoIndex;
                            fleet.Add(models[i]);
                            life.WriteLine(tick+","+serial+","+i+",enter,"+models[i]+","+vs[i].m_sourceBuilding+","+
                                vs[i].m_targetBuilding+","+vs[i].m_path);
                        }
                        var loc=vs[i].GetLastFramePosition();
                        var goal=vs[i].m_targetBuilding;
                        int distance10=-1;
                        if(goal!=0&&goal<buildings.Length&&(buildings[goal].m_flags&Building.Flags.Created)!=0)
                            distance10=Mathf.RoundToInt(Vector3.Distance(loc,buildings[goal].m_position)*10);
                        endpoints[i]=new Endpoint {position=loc,target=goal,targetDistance=distance10,path=vs[i].m_path,block=vs[i].m_blockCounter};
                        if(!sample)continue;
                        seen++;
                        var v=vs[i];
                        uint path=v.m_path;
                        byte pos=v.m_pathPositionIndex;
                        PathUnit.Position p=new PathUnit.Position(),q=new PathUnit.Position();
                        uint nextUnit=0;
                        bool ok=path!=0&&pos!=255&&ps[path].GetPosition(pos>>1,out p)&&p.m_segment!=0;
                        if(ok){
                            valid++;
                            nextUnit=ps[path].m_nextPathUnit;
                            if(!ps[path].GetNextPosition(pos>>1,out q))q=new PathUnit.Position();
                        }else{
                            // A false return can leave nonzero, obsolete slot contents in the out value.
                            // Never publish an unsuccessful lookup as an observed position.
                            p=new PathUnit.Position();
                        }
                        int vel=Mathf.RoundToInt(v.GetLastFrameVelocity().magnitude*100f);
                        if(vel<10)stopped++;
                        if(vel<0||vel>65535)throw new Exception("Out-of-range speed");
                        var point=loc;
                        // Little-endian records, fixed 36 bytes. See regional/graph/records.py.
                        frames.Write((ushort)tick); frames.Write((ushort)i); frames.Write(generation[i]);
                        frames.Write(p.m_segment); frames.Write(p.m_lane); frames.Write(v.m_lastPathOffset);
                        frames.Write((ushort)vel); frames.Write(path); frames.Write(pos); frames.Write(q.m_lane);
                        frames.Write(q.m_segment); frames.Write(nextUnit);
                        frames.Write(Mathf.RoundToInt(point.x*10)); frames.Write(Mathf.RoundToInt(point.z*10));
                        frames.Write(v.m_blockCounter); frames.Write((byte)((flags&Vehicle.Flags.WaitingPath)!=0?1:0));
                        records++;
                    }
                    if(!sample)return;
                    if(tick%16==0)Signals(tick,now);
                    var pop=Singleton<DistrictManager>.instance.m_districts.m_buffer[0].m_populationData.m_finalCount;
                    census.WriteLine(tick+","+now+","+pop+","+seen+","+valid+","+stopped+","+serial);
                    if(tick%1024==0){
                        Host.Log("tick="+tick+" n="+seen+" path="+valid+" near_stop="+stopped);
                        phases.Flush(); census.Flush(); life.Flush(); frames.Flush();
                    }
                    if(tick>=duration) {
                        for(int i=1;i<generation.Length;i++)if(generation[i]!=0)RecordLast(i,tick,"present");
                        Network("-end");
                        using(var names=Open("fleet")){
                            names.WriteLine("id,name,length");
                            foreach(ushort id in fleet){
                                var info=PrefabCollection<VehicleInfo>.GetPrefab(id);
                                names.WriteLine(id+","+info.name.Replace(',',' ')+","+F(info.m_generatedInfo.m_size.z));
                            }
                        }
                        Host.Log("COMPLETE tick="+tick+" identities="+serial+" records="+records);
                        Stop();
                    }
                }catch(Exception e){Host.Log("ERROR "+e);Stop();}
            }
        }
    }
}
