using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;
using ColossalFramework;
using ColossalFramework.Math;
using UnityEngine;

namespace TidalShow {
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
        private StreamWriter journeys,transitions,series,decisions;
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
        internal void Restart(Demand requested){Interlocked.Exchange(ref request,(int)requested);}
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
                       sm.m_metaData.m_CityName!="Tidal Demo")throw new Exception("The dedicated scenario changed");
                    lastFrame=frame;
                    runningTick++;
                    if(runningTick==0) Build();
                    if(runningTick<Stage.WarmUp)return;
                    if(runningTick==Stage.WarmUp) {
                        CheckRoads();
                        ReadyForPlay=true;
                    }
                    int cmd=Interlocked.Exchange(ref request,-1);
                    if(cmd>=0 && cmd<=2) {
                        next=(Demand)cmd;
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
            profile=plan; round++; time=0;
            finished=cancel=false; countIn=countOut=0;lastOpen=-1;
            foreach(var t in tests)t.Reset(plan);
            string path=Host.FileAt("run-"+round.ToString("00")+"-"+profile);
            if(Directory.Exists(path))throw new Exception("Please use an empty run directory");
            Directory.CreateDirectory(path);
            journeys=new StreamWriter(Path.Combine(path,"trips.csv"));
            transitions=new StreamWriter(Path.Combine(path,"changes.csv"));
            series=new StreamWriter(Path.Combine(path,"samples.csv"));
            decisions=new StreamWriter(Path.Combine(path,"decisions.csv"));
            journeys.WriteLine("policy,id,direction,request,admit,spawn,finish,retire,channel,end_cm,segment,model,path_mid,center,dx_cm,vehicle");
            transitions.WriteLine("old,new,closed,empty,inverted,opened,old_channel,new_channel,seg1,seg2,seg3,cars_on_closure");
            series.WriteLine("frame,state,split,next,strip,occupied,progress,requests,fixed_wait,tidal_wait,fixed_active,tidal_active,fixed_passed,tidal_passed,fixed_done,tidal_done");
            decisions.WriteLine("frame,recent_in,recent_out,in_queue,out_queue,current,target");
            Host.Log("START round="+round+" profile="+plan+" per_arm="+tests[0].calls.Count);
        }
        private void CloseLog(){
            foreach(var writer in new[]{journeys,transitions,series,decisions})if(writer!=null)writer.Dispose();
            journeys=transitions=series=decisions=null;
        }
        // Write the completion marker only after closing all raw files. Aborted
        // rounds keep their partial observations but can never count as results.
        private void WriteResult(){
            string path=Host.FileAt("run-"+round.ToString("00")+"-"+profile);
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
        private static void ConfirmClear(Route route){
            var vehicles=Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
            for(int i=1;i<vehicles.Length;i++){
                if((vehicles[i].m_flags & Vehicle.Flags.Spawned)==0)continue;
                var p=vehicles[i].GetLastFramePosition();
                if(Mathf.Abs(p.z-route.pos.z)<Stage.Pitch*.5f &&
                   Mathf.Abs(p.x-Stage.Origin.x)<100 && Mathf.Abs(p.y-Stage.Origin.y)<3)
                    throw new Exception("Unexpected vehicle on closed lane: "+i);
            }
        }
        private void Control(Test a){
            if(time%256==0){
                countIn=a.Recent(time,0);
                countOut=a.Recent(time,1);
                a.target=cancel ? 2:a.Choose(time,countIn,countOut);
                decisions.WriteLine(time+","+countIn+","+countOut+","+a.waiting[0].Count+","+a.waiting[1].Count+","+a.current+","+a.target);
            }
            if(cancel)a.target=2;
            if(a.close<0 && a.current!=a.target) {
                a.delta=a.target>a.current?1:-1;
                int ch=Math.Min(a.current,a.current+a.delta);
                a.close=a.delta>0?6-ch:ch;
                a.open=6-a.close;
                a.commanded=time;
                a.emptyAt=-1;
                priorCars=a.routes[a.close].active.Count;
                Host.Log("DRAIN t="+time+" active="+priorCars+" strip="+Stage.Physical(a.close)+" ids="+Ids(a.routes[a.close]));
            }
            if(a.close<0)return;
            var old=a.routes[a.close];
            var to=a.routes[a.open];
            if(to.active.Count!=0)throw new Exception("Reserved route occupied");
            if(old.active.Count!=0) {
                if(a.emptyAt>=0)throw new Exception("Closed lane refilled");
                return;
            }
            if(a.emptyAt<0){
                CheckDirection(old);
                ConfirmClear(old);
                a.emptyAt=time;
                Host.Log("TRANSFER t="+time+" active=0");
            }
            int elapsed=time-a.emptyAt;
            if(elapsed>0 && elapsed%16==0)ConfirmClear(old);
            if(elapsed<Stage.Transit)return;
            if(elapsed==Stage.Transit) {
                Reverse(old,to);
                Host.Log("INVERT t="+time+" verified on "+Ids(to));
            }
            if(elapsed<Stage.Transit+Stage.Clear)return;
            CheckDirection(to);
            var original=to.pos;
            Ready(to);
            if(Vector3.Distance(original,to.pos)>0.15f) throw new Exception("Reversal moved centerline");
            int after=a.current+a.delta;
            transitions.WriteLine(a.current+","+after+","+a.commanded+","+a.emptyAt+","+
                (a.emptyAt+Stage.Transit)+","+time+","+a.close+","+a.open+","+Ids(to)+","+priorCars);
            a.current=after;
            lastOpen=time;
            a.close=-1;
            a.changes++;
            Host.Log("OPEN t="+time+" split="+after+"/"+(4-after));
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
            }
            time++;
        }
        private void Publish(Test b,Test a){
            var s=new Snapshot {Round=round,Profile=profile,Time=time,Split=a.current,Next=a.current,
                Count=b.calls.Count,Switches=a.changes,RecentIn=a.Recent(time+1,0),RecentOut=a.Recent(time+1,1),LastOpen=lastOpen,
                Fixed=b.Inspect(),Tidal=a.Inspect(),Phase=finished?Step.Complete:cancel?Step.Reset:Step.Open};
            if(finished){s.FixedPeaks=(int[])b.peaks.Clone();s.TidalPeaks=(int[])a.peaks.Clone();}
            if(a.close>=0){
                s.Next=a.current+a.delta;
                s.Strip=Stage.Physical(a.close);
                s.Occupants=a.routes[a.close].active.Count;
                s.Closed=a.commanded;s.Empty=a.emptyAt;
                if(a.emptyAt<0)s.Phase=Step.Drain;
                else {
                    s.Motion=Mathf.Clamp01((time-a.emptyAt)/(float)Stage.Transit);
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
