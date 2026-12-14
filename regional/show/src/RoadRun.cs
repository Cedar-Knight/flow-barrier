using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;
using ColossalFramework;
using ColossalFramework.Math;
using UnityEngine;

namespace TidalBarrier {
    // Only the simulation manager touches vehicles, network buffers and journey files.
    internal sealed partial class RoadRun : ISimulationManager {
        private readonly ThreadProfiler profiler=new ThreadProfiler();
        public string GetName(){return "Tidal / matched roads";}
        public ThreadProfiler GetSimulationProfiler(){return profiler;}
        public void EarlyUpdateData(){}
        public void UpdateData(SimulationManager.UpdateMode mode){}
        public void LateUpdateData(SimulationManager.UpdateMode mode){}
        public void GetData(FastList<ColossalFramework.IO.IDataContainer> data){}

        private Test[] tests={new Test(0),new Test(1)};
        private StreamWriter journeys,transitions,series,decisions,moments,offers,clearance,mechanics;
        private Detectors detectors;
        private bool truck,entryRule,nextTruck,nextRule;
        private int quiet=-1,firstTravel,lastTravel;
        private bool unavailable;
#if SHOW_TEST
        private int missingFor;
#endif
        private float margin;
        private int Transit {get{return Stage.TransferTime(truck);}}
        private int runningTick=-1,time=-Stage.WarmUp,round;
        private uint lastFrame;
        private Demand profile,next;
        private bool finished,cancel,failed;
        private volatile bool closed;
        private int request=-1;
        private int countIn,countOut;
        private readonly object gate=new object();
        internal volatile Snapshot View=new Snapshot{Phase=Step.Setup,Fixed=new Metrics(),Tidal=new Metrics()};
        internal volatile bool ReadyForPlay;
        internal void Restart(Demand requested,bool machine,bool entry){
            Interlocked.Exchange(ref request,(int)requested+(machine?4:0)+(entry?8:0));
        }
        internal void Shutdown(){
            closed=true;
            lock(gate){CloseLog();}
        }

        public void SimulationStep(int subStep) {
            if(closed||failed||subStep<=0)return;
            lock(gate) {
                if(closed||failed)return;
                try{
                    var sm=Singleton<SimulationManager>.instance;
                    var frame=sm.m_currentFrameIndex;
                    if(frame==lastFrame)return;
                    if(runningTick>=0 && frame-lastFrame!=1)throw new Exception("Simulation frame gap "+lastFrame+" -> "+frame);
                    if(sm.m_metaData==null || sm.m_metaData.m_updateMode!=SimulationManager.UpdateMode.NewGameFromScenario ||
                       sm.m_metaData.m_CityName!="Tidal Barrier")throw new Exception("The dedicated scenario changed");
                    lastFrame=frame;
                    runningTick++;
                    if(runningTick==0) Build();
                    if(runningTick<Stage.WarmUp)return;
                    if(runningTick==Stage.WarmUp) {
                        CheckRoads();
                        ReadyForPlay=true;
                    }
                    int cmd=Interlocked.Exchange(ref request,-1);
                    if(cmd>=0 && cmd<=14 && (cmd&3)<3) {
                        next=(Demand)(cmd&3);
                        nextTruck=(cmd&4)!=0;nextRule=(cmd&8)!=0;
                        if(round==0 || finished) Begin(next);
                        else if(!cancel){
                            cancel=true;
                            Host.Log("CANCEL round="+round+" frame="+time+" drain before replay");
                        }
                    }
                    if(round==0||finished)return;
                    Advance();
                }catch(Exception e){
                    failed=true;
                    Host.Log("ERROR simulation "+e);
                    View=new Snapshot {Phase=Step.Halt,Issue=e.Message};
                    CloseLog();
                }
            }
        }

        private void Build(){
            random=new Randomizer(87421);
            road=PrefabCollection<NetInfo>.FindLoaded("HighwayRamp");
            car=PrefabCollection<VehicleInfo>.FindLoaded("Sedan");
            if(road==null || car==null || !(car.m_vehicleAI is PassengerCarAI))
                throw new Exception("A required built-in vehicle or road is missing");
            if(car.m_generatedInfo.m_size.z>=Stage.EntryGap || car.m_generatedInfo.m_size.x>=Stage.Pitch-1.5f)
                throw new Exception("Vehicle dimensions not supported");
            var types=new List<VehicleInfo>{car,car};
            foreach(string model in new[]{"Station-wagon","Sports-car","Suv","Hatchback","Electric Car 02","Electric Car 03"}){
                var asset=PrefabCollection<VehicleInfo>.FindLoaded(model);
                if(asset!=null && asset.m_vehicleAI is PassengerCarAI &&
                   asset.m_generatedInfo.m_size.z<Stage.EntryGap && asset.m_generatedInfo.m_size.x<Stage.Pitch-1.5f)
                    types.Add(asset);
            }
            fleet=types.ToArray();
            int index=0;
            foreach(var t in tests)AssignTracks(t,ref index);
            Host.Log("Built two isolated roads at "+Stage.Origin+" "+road.name+" "+car.name+" "+car.m_vehicleAI.GetType().Name+" size "+car.m_generatedInfo.m_size);
        }
        private void CheckRoads(){
            var used=new HashSet<ushort>();
            foreach(var t in tests){
                foreach(var route in t.routes) Ready(route);
                foreach(int ch in new int[]{0,1,4,3}) {
                    Route r=t.routes[ch];
                    CheckDirection(r);
                    foreach(ushort id in r.segments)if(!used.Add(id))throw new Exception("Cross-board segment "+id);
                    if(Mathf.Abs(r.pos.z-(Stage.Origin.z+Stage.Lane(t.board,Stage.Physical(ch))))>0.2f ||
                       Mathf.Abs(r.pos.y-Stage.Origin.y)>0.5f) throw new Exception("Unexpected road height or offset "+r.pos);
                    Host.Log(t.Key+" channel="+ch+" start="+r.pos+" end="+r.end+" ids="+Ids(r));
                }
            }
        }
        private void Begin(Demand plan) {
            truck=nextTruck;entryRule=nextRule;
            detectors=new Detectors();
            quiet=-1;firstTravel=lastTravel=0;margin=100;unavailable=false;
#if SHOW_TEST
            missingFor=File.Exists(Host.FileAt("fault.txt"))?96:0;
#endif
            profile=plan; round++; time=0;
            finished=cancel=false; countIn=countOut=0;lastOpen=-1;
            foreach(var t in tests)t.Reset(plan);
            string path=Host.FileAt("run-"+round.ToString("00")+"-"+profile);
            if(Directory.Exists(path))throw new Exception("Please use an empty run directory");
            Directory.CreateDirectory(path);
            File.WriteAllText(Path.Combine(path,"setup.csv"),"round,profile,mechanism,policy,transfer,hold,interval\n"+
                round+","+plan+","+(truck?"Truck":"Spine")+","+(entryRule?"Entry":"Pair")+","+Transit+","+Stage.Clear+","+Detectors.Interval+"\n");
            moments=new StreamWriter(Path.Combine(path,"stations.csv"));
            offers=new StreamWriter(Path.Combine(path,"votes.csv"));
            clearance=new StreamWriter(Path.Combine(path,"interlock.csv"));
            mechanics=new StreamWriter(Path.Combine(path,"motion.csv"));
            moments.WriteLine("t,station,direction,width,inbound,outbound,speed_ratio,occupancy,stopped");
            offers.WriteLine("t,width,west,east,proposal,west_pressure,east_pressure");
            clearance.WriteLine("t,closed,registered,physical,confirmed,stage");
            mechanics.WriteLine("t,closed,step,old,new,end_x,end_z,quarter_z,center_z,wheel_rad,steer_rad,max_bend,max_error,max_step");
            journeys=new StreamWriter(Path.Combine(path,"trips.csv"));
            transitions=new StreamWriter(Path.Combine(path,"changes.csv"));
            series=new StreamWriter(Path.Combine(path,"samples.csv"));
            decisions=new StreamWriter(Path.Combine(path,"decisions.csv"));
            journeys.WriteLine("policy,id,direction,request,admit,spawn,finish,retire,channel,end_cm,segment,model,path_mid,center,dx_cm,vehicle");
            transitions.WriteLine("old,new,closed,empty,inverted,opened,old_channel,new_channel,seg1,seg2,seg3,cars_on_closure");
            series.WriteLine("frame,state,split,next,strip,occupied,progress,requests,fixed_wait,tidal_wait,fixed_active,tidal_active,fixed_passed,tidal_passed,fixed_done,tidal_done");
            decisions.WriteLine("frame,recent_in,recent_out,in_queue,out_queue,current,target");
            Host.Log("START round="+round+" profile="+plan+" per_arm="+tests[0].calls.Count+" mechanism="+(truck?"Truck":"Spine")+" rule="+(entryRule?"Entry":"Pair"));
        }
        private void CloseLog(){
            foreach(var writer in new[]{journeys,transitions,series,decisions,moments,offers,clearance,mechanics})if(writer!=null)writer.Dispose();
            journeys=transitions=series=decisions=moments=offers=clearance=mechanics=null;
        }
        // Write the completion marker only after closing all raw files. Aborted
        // rounds keep their partial observations but can never count as results.
        private void WriteResult(){
            string path=Host.FileAt("run-"+round.ToString("00")+"-"+profile);
            File.WriteAllText(Path.Combine(path,"envelope.csv"),"minimum_side_margin,first_transition,last_transition\n"+
                margin.ToString("F5",Host.Inv)+","+firstTravel+","+lastTravel+"\n");
            using(var result=new StreamWriter(Path.Combine(path,"result.csv"))){
                result.WriteLine("policy,profile,trips,total_frames,entry_frames,road_frames,peak_waiting,in_trips,in_frames,out_trips,out_frames,swaps,borrowed,gap_checks,min_gap,last_frame");
                foreach(var t in tests)result.WriteLine(t.Key+","+profile+","+t.complete+","+t.total+","+t.entryWait+","+
                    t.roadTime+","+t.peakQueue+","+t.byDirection[0]+","+t.directionFrames[0]+","+t.byDirection[1]+","+
                    t.directionFrames[1]+","+t.changes+","+t.borrowed+","+t.pairFrames+","+t.closest.ToString("F4",Host.Inv)+","+time);
            }
        }
        private static string Ids(Route r){return r.segments[0]+","+r.segments[1]+","+r.segments[2];}
        private int priorCars,lastOpen=-1;
        // Independent of the reservation ledger. Include every spawned vehicle in
        // the game, even an unexpected entrant that is not on the demo's trip list.
        private static bool Finite(float x){return !float.IsNaN(x)&&!float.IsInfinity(x);}
        private static int PhysicalOccupancy(Route route){
            int occupants=0;
            var vehicles=Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
            for(int i=1;i<vehicles.Length;i++){
                if((vehicles[i].m_flags & Vehicle.Flags.Spawned)==0)continue;
                var frame=vehicles[i].GetLastFrameData();
                var p=frame.m_position;
                if(!Finite(p.x+p.y+p.z))return -1;
                float dx=Mathf.Abs(p.x-Stage.Origin.x),dy=Mathf.Abs(p.y-Stage.Origin.y),dz=Mathf.Abs(p.z-route.pos.z);
                if(dx>200||dz>100||dy>75)continue;
                var info=vehicles[i].Info;
                if(info==null||info.m_generatedInfo==null)return -1;
                var size=info.m_generatedInfo.m_size;
                if(!(size.x>0&&size.y>0&&size.z>0)||!Finite(size.x+size.y+size.z))return -1;
                var rot=frame.m_rotation;
                float norm=Quaternion.Dot(rot,rot);
                if(!Finite(norm)||Mathf.Abs(norm-1f)>.01f)return -1;
                // Project the oriented body on all three scene axes. A centre point
                // outside the strip is insufficient when a body intrudes sideways.
                Vector3 right=rot*Vector3.right*(size.x*.5f),front=rot*Vector3.forward*(size.z*.5f);
                Vector3 roof=rot*Vector3.up*size.y;
                float halfW=Mathf.Abs(right.z)+Mathf.Abs(front.z)+Mathf.Abs(roof.z);
                float halfL=Mathf.Abs(right.x)+Mathf.Abs(front.x)+Mathf.Abs(roof.x);
                float halfH=Mathf.Abs(right.y)+Mathf.Abs(front.y)+Mathf.Abs(roof.y);
                if(dz<=Stage.Pitch*.5f+.82f+halfW && dx<=100+halfL && dy<=3+halfH)occupants++;
            }
            return occupants;
        }
        private void Control(Test a){
            detectors.Close(time,a.current,moments);
            if(time>0&&time%Detectors.Interval==0){
                offers.WriteLine(time+","+a.current+","+detectors.West+","+detectors.East+","+detectors.Target+","+
                     detectors.WestPressure.ToString("F6",Host.Inv)+","+detectors.EastPressure.ToString("F6",Host.Inv));
            }
            if(time%(entryRule?256:Detectors.Interval)==0){
                countIn=a.Recent(time,0);
                countOut=a.Recent(time,1);
                a.target=(cancel||time>=Stage.End)?2:entryRule?a.Choose(time,countIn,countOut):detectors.Target;
                decisions.WriteLine(time+","+countIn+","+countOut+","+a.waiting[0].Count+","+a.waiting[1].Count+","+a.current+","+a.target);
            }
            if(cancel)a.target=2;
            if(a.close<0 && a.current!=a.target) {
                a.delta=a.target>a.current?1:-1;
                int ch=Math.Min(a.current,a.current+a.delta);
                a.close=a.delta>0?6-ch:ch;
                a.open=6-a.close;
                a.commanded=time;
                a.emptyAt=-1;quiet=-1;
                priorCars=a.routes[a.close].active.Count;
                Host.Log("DRAIN t="+time+" active="+priorCars+" strip="+Stage.Physical(a.close)+" ids="+Ids(a.routes[a.close]));
            }
            if(a.close<0)return;
            var old=a.routes[a.close];
            var to=a.routes[a.open];
            if(to.active.Count!=0)throw new Exception("Reserved route occupied");
            int occupied=PhysicalOccupancy(old);
#if SHOW_TEST
            // Interrupt an otherwise empty pair of scans. The production actuator
            // must discard the previous observation and reacquire both samples.
            if(a.changes==0&&a.emptyAt<0&&missingFor>0&&(quiet>=0||missingFor<96)){
                if(missingFor==96)Host.Log("CHECK lost independent scan at "+time);
                occupied=-1;missingFor--;
                if(missingFor==0)Host.Log("CHECK last lost scan at "+time);
            }
#endif
            unavailable=occupied<0;
            if(old.active.Count!=0||occupied!=0){
                quiet=-1;
                clearance.WriteLine(time+","+a.commanded+","+old.active.Count+","+occupied+",0,"+(unavailable?"unknown":"drain"));
                if(a.emptyAt>=0)throw new Exception("Closed lane refilled");
                if(time-a.commanded>2048)throw new Exception("Clearance not confirmed");
                return;
            }
            if(a.emptyAt<0){
                CheckDirection(old);
                if(quiet<0){
                    quiet=time;
                    clearance.WriteLine(time+","+a.commanded+",0,0,0,observe");return;
                }
                if(time-quiet!=1)throw new Exception("Discontinuous clearance");
                a.emptyAt=time;
                Host.Log("TRANSFER t="+time+" active=0");
            }
            int elapsed=time-a.emptyAt;
            clearance.WriteLine(time+","+a.commanded+",0,0,1,"+(elapsed<Transit?"move":elapsed==Transit?"invert":elapsed>=Transit+Stage.Clear?"open":"verify"));
            if(elapsed<=Transit&&!truck)ConfirmPose(a,elapsed);
            if(elapsed<Transit)return;
            if(elapsed==Transit) {
                Reverse(old,to);
                Host.Log("INVERT t="+time+" verified on "+Ids(to));
            }
            if(elapsed<Transit+Stage.Clear)return;
            if(!truck)Articulation.Table.Confirm(Transit);
            CheckDirection(to);
            var original=to.pos;
            Ready(to);
            if(Vector3.Distance(original,to.pos)>0.15f) throw new Exception("Reversal moved centerline");
            int after=a.current+a.delta;
            transitions.WriteLine(a.current+","+after+","+a.commanded+","+a.emptyAt+","+
                (a.emptyAt+Transit)+","+time+","+a.close+","+a.open+","+Ids(to)+","+priorCars);
            lastTravel=time-a.commanded;
            if(a.changes==0)firstTravel=lastTravel;
            a.current=after;
            lastOpen=time;
            a.close=-1;
            a.changes++;
            Host.Log("OPEN t="+time+" split="+after+"/"+(4-after));
        }
        private static string Number(double d){return d.ToString("G12",Host.Inv);}
        private void ConfirmPose(Test a,int tick){
            var pose=Articulation.Table;pose.Confirm(tick);
            int sign=a.delta,origin=(a.current-2)*5;
            mechanics.WriteLine(time+","+a.commanded+","+tick+","+a.current+","+(a.current+sign)+","+
                Number(pose.X[tick,Articulation.Count])+","+Number(origin+sign*pose.Z[tick,0])+","+
                Number(origin+sign*pose.Z[tick,17])+","+Number(origin+sign*pose.Z[tick,34])+","+
                Number(sign*pose.Roll[tick])+","+Number(sign*pose.Steer[tick])+","+
                Number(pose.JointAngle[tick])+","+Number(pose.LengthError[tick])+","+Number(pose.PeakTravel[tick]));
        }
        private void Advance(){
            if(time>Stage.StopAt)throw new Exception("Timeout while checking the last car");
            Test b=tests[0],a=tests[1];
            foreach(var t in tests) {
                foreach(var r in t.routes) ReadCars(t,r,time);
                MeasureSpacing(t);
                for(int i=1;i<=2;i++)if(t.routes[i].active.Count!=0 && t.routes[6-i].active.Count!=0)
                    throw new Exception("Conflicting passenger traffic");
            }
            Control(a);
            if(!cancel)foreach(var t in tests) {
                while(t.released<t.calls.Count && t.calls[t.released].request<=time){
                    Trip tr=t.calls[t.released++];
                    t.waiting[tr.d].Enqueue(tr);
                }
                Submit(t,time);
                int holding=t.waiting[0].Count+t.waiting[1].Count;
                t.peakQueue=Math.Max(t.peakQueue,holding);
                int sample=time/Stage.HistoryStep;
                t.peaks[sample]=Math.Max(t.peaks[sample],holding);
                if(t.released!=holding+t.Count+t.complete)throw new Exception("Trip accounting error");
            }
            if(b.released!=a.released)throw new Exception("Requests diverged");
            if(cancel && b.Count==0 && a.Count==0 && a.close<0 && a.current==2){
                CloseLog();CheckRoads();Begin(next);return;
            }
            bool done=!cancel && time>=Stage.End && a.current==2 && a.close<0 &&
                b.complete==b.calls.Count && a.complete==a.calls.Count;
            if(done) {
                foreach(var t in tests){
                    if(t.total!=t.entryWait+t.roadTime || t.passed!=t.complete || t.Count!=0)
                        throw new Exception("Final ledger mismatch");
                    Host.Log(t.Key+" finished="+t.complete+" total="+t.total+" wait="+t.entryWait+" road="+t.roadTime+
                              " peak="+t.peakQueue+" pair_checks="+t.pairFrames+" min_gap="+t.closest.ToString("F3",Host.Inv)+
                              " before="+t.before+" borrowed="+t.borrowed+" after="+t.after);
                }
                CheckRoads();
                Host.Log("COMPLETE round="+round+" t="+time+" changes="+a.changes);
                finished=true;
            }
            Publish(b,a);
            if(done){CloseLog();WriteResult();}
            if(time%512==0 && !done) {
                Host.Log("t="+time+" fixed="+b.complete+" tidal="+a.complete+" queued="+View.Fixed.Waiting+"/"+View.Tidal.Waiting);
                journeys.Flush();transitions.Flush();series.Flush();decisions.Flush();
                moments.Flush();offers.Flush();clearance.Flush();mechanics.Flush();
            }
            time++;
        }
        private void Publish(Test b,Test a){
            var s=new Snapshot {Round=round,Profile=profile,Time=time,Split=a.current,Next=a.current,
                Count=b.calls.Count,Switches=a.changes,RecentIn=a.Recent(time+1,0),RecentOut=a.Recent(time+1,1),LastOpen=lastOpen,
                Fixed=b.Inspect(),Tidal=a.Inspect(),Phase=finished?Step.Complete:cancel?Step.Reset:Step.Open};
            s.Truck=truck;s.EntryRule=entryRule;s.FirstTravel=firstTravel;s.LastTravel=lastTravel;
            s.West=detectors.West;s.East=detectors.East;s.Seen=detectors.Seen;
            s.WestIn=detectors.In[0,0];s.WestOut=detectors.In[0,1];
            s.EastIn=detectors.In[1,0];s.EastOut=detectors.In[1,1];
            s.WestPressure=detectors.WestPressure;s.EastPressure=detectors.EastPressure;
            s.MinClearance=margin;s.NoScan=unavailable;
            if(finished){s.FixedPeaks=(int[])b.peaks.Clone();s.TidalPeaks=(int[])a.peaks.Clone();}
            if(a.close>=0){
                s.Next=a.current+a.delta;
                s.Strip=Stage.Physical(a.close);
                s.Occupants=a.routes[a.close].active.Count;
                s.Closed=a.commanded;s.Empty=a.emptyAt;
                if(a.emptyAt<0)s.Phase=Step.Drain;
                else {
                    s.DriveFrame=Math.Min(Transit,time-a.emptyAt);
                    s.Interlocked=true;
                    s.Motion=Mathf.Clamp01((time-a.emptyAt)/(float)Transit);
                    s.Phase=s.Motion>=1f?Step.Check:Step.Transfer;
                }
            }
            s.SpeedHint=s.Phase==Step.Transfer||s.Phase==Step.Check ? 1:s.Phase==Step.Drain?2:3;
            if(time%8==0 || s.Phase!=View.Phase || s.Switches!=View.Switches)
                series.WriteLine(time+","+s.Phase+","+s.Split+","+s.Next+","+s.Strip+","+s.Occupants+","+
                    s.Motion.ToString("F4",Host.Inv)+","+b.released+","+s.Fixed.Waiting+","+s.Tidal.Waiting+","+
                    s.Fixed.Driving+","+s.Tidal.Driving+","+b.passed+","+a.passed+","+b.complete+","+a.complete);
            View=s;
        }
    }
}
