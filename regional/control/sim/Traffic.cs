using System;
using System.Collections.Generic;
using System.IO;
using TidalDecision;

namespace TidalRegion {
    internal sealed class Car {
        public int Id,Start,Category,Next,Ready,Enter=-1,Finish=-1,Halt,Distance,Nominal,AtJ=-1,AtB=-1;
        public int[] Route;
        public bool Borrowed;
        public double Speed;
        public Car(int id,Trip trip,Layout network){
            Id=id;Start=trip.Depart;Route=network.Paths[trip.Pattern];Category=Math.Min(3,trip.Pattern);
        }
    }
    internal sealed class Row {
        public readonly Queue<Car> Cars=new Queue<Car>(8);
        public int Send,Accept;
        public int Number{get{return Cars.Count;}}
        public bool Empty{get{return Cars.Count==0;}}
    }
    internal sealed class Cell {
        public readonly CellSpec S;
        public readonly Row[] Tracks;
        public readonly Queue<Car> Pad=new Queue<Car>();
        public int Lanes,AcceptLanes,Total,Entered,Left,Peak,RecordIn,RecordOut;
        public int PendingIn,PendingOut,Turning;
        public Cell(CellSpec spec){
            S=spec;Lanes=AcceptLanes=spec.Count;
            Tracks=new Row[spec.Zone<0?Lanes:3];
            for(int i=0;i<Tracks.Length;i++)Tracks[i]=new Row();
        }
        public int Storage{get{return S.Storage*Lanes;}}
        public bool Crowded{get{return Total>=Math.Max(1,Storage-1);}}
        public void Request(Car car) {
            if(Pad.Count<10)PendingIn++;
            Pad.Enqueue(car);
        }
        internal bool Take(Car car,int now,Scenario scene,bool active,int through=-1){
            if(Total>=Storage||AcceptLanes==0)return false;
            // Vehicles already on a sealed strip can continue along it until the end of
            // their zone. A crossing from another lane, side street or zone has no token.
            int best=-1;
            if(through>=0){
                Data.Require(through==AcceptLanes&&through==Lanes-1,"Invalid drain movement");
                if(Tracks[through].Number<S.Storage&&now>=Tracks[through].Accept)best=through;
            }
            for(int i=0;i<AcceptLanes;i++){
                var row=Tracks[i];
                if(row.Number<S.Storage&&now>=row.Accept&&(best<0||row.Number+(best==through?1:0)<Tracks[best].Number))best=i;
            }
            if(best<0)return false;
            if(car.Next==0){
                car.Enter=now;
                PendingOut++;
                if(Pad.Count>10)PendingIn++;
            }
            var slot=Tracks[best];
            slot.Accept=now+2;
            slot.Cars.Enqueue(car);
            if(best==2&&S.Zone>=0)car.Borrowed=true;
            // Weather applies city-wide. Works and incidents reduce service on the affected strip.
            bool impact=active&&(scene.Kind=="rain"||S.Position==scene.Location&&S.Direction==0);
            int travel=impact?(int)Math.Ceiling(S.Travel/scene.Speed):S.Travel;
            car.Ready=now+travel;
            car.Speed=(double)S.Travel/travel;
            car.Nominal+=S.Travel;
            car.Distance+=(int)Math.Round(S.Length*10);
            car.Next++;
            Total++;Entered++;RecordIn++;
            if(Total>Peak)Peak=Total;
            return true;
        }
        internal int ReadSensor(int t,out double mean){
            int stopped=0;
            double sum=0;
            for(int i=0;i<Lanes;i++){
                foreach(var car in Tracks[i].Cars){
                    if(car.Ready>t)sum+=car.Speed;
                    else stopped++;
                }
            }
            mean=Total>0?sum/Total:1;
            return stopped;
        }
    }

    // Interlock is independent of traffic inference. A missing clearance indication is never a go signal.
    internal sealed class Interlock {
        public int Split=2,Request,Changes,Aborts,ClosedTime,Checks,BlockedChecks,MaxDrain,LastOpen=-999;
        public int Move=-1,Closed=-1,Target=2,Verified=-1,SegmentCount;
        public readonly int Zone;
        private readonly int duration;
        private readonly Layout map;
        private readonly Cell[] network;
        private int donor;
        private int confirmations,progress,lastCount;
        public bool Busy{get{return Closed>=0;}}
        private readonly Action<string> write;
        public Interlock(int zone,Layout layout,Cell[] cells,int transfer,Action<string> output){
            Zone=zone;map=layout;network=cells;duration=transfer;write=output;
            SegmentCount=Zone==0?layout.Join:layout.Count-layout.Join;
        }
        private int OldCount{get{return donor==1?4-Split:Split;}}
        private Cell At(int pos,int dir){return network[map.Strip[pos,dir]];}
        private int First{get{return Zone==0?0:map.Join;}}
        private int End{get{return Zone==0?map.Join:map.Count;}}
        private int Occupied(){
            int n=0;
            for(int p=First;p<End;p++)n+=At(p,donor).Tracks[OldCount-1].Number;
            return n;
        }
        private void Seal(int delta) {
            donor=delta>0?1:0;
            for(int p=First;p<End;p++){
                var c=At(p,donor);
                Data.Require(c.Lanes==OldCount&&c.AcceptLanes==OldCount,"Unexpected physical allocation");
                c.AcceptLanes=OldCount-1;
            }
        }
        private void Apply(int count) {
            Split=count;
            for(int p=First;p<End;p++){
                var a=At(p,0);var b=At(p,1);
                a.Lanes=a.AcceptLanes=count;
                b.Lanes=b.AcceptLanes=4-count;
            }
        }
        private void Emit(int t,string reason,int n){
            if(write!=null)write(Zone+","+t+","+reason+","+Split+","+Target+","+n);
        }
        public void Step(int t,bool valid){
            if(!Busy){
                int goal=Request+2;
                if(goal==Split||t-LastOpen<(Split==2?45:30)||!valid)return;
                if(goal!=2&&Split!=2)goal=2;
                Target=goal;Closed=t;Move=Verified=-1;confirmations=0;
                Data.Require(Math.Abs(Split-Target)==1&&Target>=1&&Target<=3,"Invalid change");
                Seal(Target-Split);
                lastCount=Occupied();
                Emit(t,"close",lastCount);
            }
            int count=Occupied();
            Data.Require(count<=lastCount,"New arrival on sealed strip");
            lastCount=count;
            ClosedTime++;Checks++;
            if(!valid){BlockedChecks++;confirmations=0;return;}
            if(Move<0){
                if(t-Closed>=150||Target!=2&&Request+2!=Target){
                    Emit(t,"abort",count);Apply(Split);
                    Aborts++;Closed=-1;LastOpen=t;return;
                }
                if(count!=0){confirmations=0;return;}
                if(++confirmations<2)return;
                Move=t;progress=0;MaxDrain=Math.Max(MaxDrain,t-Closed);Emit(t,"move",0);
            }
            if(count!=0)throw new Exception("Strip refilled during transfer");
            if(t>Move&&progress<duration)progress++;
            if(progress<duration)return;
            if(Verified<0){Verified=t;confirmations=1;Emit(t,"check",0);return;}
            if(++confirmations<3)return;
            Emit(t,"open",count);
            Changes++;LastOpen=t;
            Apply(Target);Closed=-1;
        }
        public void Check(){
            for(int p=First;p<End;p++){
                var a=At(p,0);var b=At(p,1);
                Data.Require(a.Lanes+b.Lanes==4&&a.AcceptLanes+b.AcceptLanes==4-(Busy?1:0),"Width violation");
                for(int i=0;i<3;i++){
                    if(i>=a.Lanes&&!a.Tracks[i].Empty||i>=b.Lanes&&!b.Tracks[i].Empty)
                        throw new Exception("Car in opposite strip");
                    if(i>0&&!a.Tracks[i].Empty&&!b.Tracks[3-i].Empty)
                        throw new Exception("Opposing occupation");
                }
            }
        }
    }

    internal sealed partial class Run {
        internal const int End=1140,Window=15,MaxTime=4800;
        internal readonly Layout net;
        internal readonly Scenario scene;
        internal readonly string rule;
        internal readonly Cell[] cells;
        internal readonly Interlock[] doors;
        internal readonly Car[] cars;
        internal readonly int duration;
        internal readonly int[] forward,backward;
        internal int issued,completed,atEnd,spill,upstream,branchMax,queueMax,servedAtEnd;
        internal int jAtEnd,jAtPeak,bAtPeak,atPeak,approachSeconds;
        internal int reverseAtJ,reverseJEnd,reverseJPeak,reverseFull,reverseBoth;
        internal int reverseBlock,reverseAttempts,firstReverseBlock=-1;
        internal long waitingSum,driveSum;
        internal int endTrip,transported;
        internal int earliestSpill=-1,spread=-1,blockedAtJ,firstBlockedJ=-1,blockingAttempts;
        private bool noSpaceAtJ,noSpaceReverse;
        internal static bool Service(int elapsed,int percent){
            // At most one discharge per two seconds per lane. Remove whole opportunities
            // so a 50% service event cannot synchronize with a two-second headway.
            int slot=elapsed/2;
            return (slot+1)*percent/100>slot*percent/100;
        }
        internal int priorDemandMoves,throughGate;
        internal readonly List<string> changes=new List<string>();
        private void Move(Cell c,int t,bool ev){
            var spec=c.S;
            // Green, amber lost time and side-road green use a common experimental clock.
            bool red=false;
            if(spec.Signal){
                int phase=(t+spec.Phase)%45;
                int primary=30;
                if(ev&&spec.End==net.Roads[net.Branch].End)primary=Math.Max(3,primary*(100-scene.Cut)/100);
                red=spec.Major?phase>=primary:phase<32||phase>=43;
            }
            if(ev&&(scene.Kind=="rain"||spec.Position==scene.Location&&spec.Direction==0)){
                // Deterministic fractional capacity, shared across policy runs.
                if(!Service(t-scene.Onset,scene.CapacityPct))red=true;
            }
            if(c.Total==0)return;
            for(int turn=0;turn<c.Lanes;turn++){
                int k=(turn+(c.AcceptLanes<c.Lanes?c.Lanes-1:(t/2)%c.Lanes))%c.Lanes;
                var lane=c.Tracks[k];
                if(lane.Empty)continue;
                var v=lane.Cars.Peek();
                if(v.Ready>t)continue;
                bool finish=v.Next==v.Route.Length;
                if(lane.Send>t||red)continue;
                if(!finish){
                    var to=cells[v.Route[v.Next]];
                    int drain=k>=c.AcceptLanes&&spec.Zone==to.S.Zone&&spec.Direction==to.S.Direction&&
                        Math.Abs(spec.Position-to.S.Position)==1?k:-1;
                    if(!to.Take(v,t,scene,ev,drain)){
                        if(c.S.Index==net.Strip[net.Join-1,0]&&to.S.Index==net.Strip[net.Join,0]&&to.Total>=to.Storage){
                            noSpaceAtJ=true;blockingAttempts++;
                        }else if(c.S.Index==net.Strip[net.Join,1]&&to.S.Index==net.Strip[net.Join-1,1]&&to.Total>=to.Storage){
                            noSpaceReverse=true;reverseAttempts++;
                        }
                        continue;
                    }
                    if(to.S.Zone>=0&&doors[to.S.Zone].Changes>0&&v.Start<doors[to.S.Zone].LastOpen)priorDemandMoves++;
                    if(spec.Index==net.Branch&&to.S.Index==net.Strip[net.Join,0])c.Turning++;
                }
                if(v.Category<3&&c.S.End==net.Roads[net.Branch].End&&v.AtJ<0){
                    v.AtJ=t;
                    if(v.Category==1)reverseAtJ++;else throughGate++;
                }
                lane.Cars.Dequeue();
                c.Total--;c.Left++;c.RecordOut++;
                lane.Send=t+2;
                if(finish){
                    Data.Require(v.Finish<0&&t>v.Enter,"Trip was not in service");
                    v.Finish=t;v.Halt=t-v.Enter-v.Nominal;
                    Data.Require(v.Halt>=0,"Negative travel loss");
                    if(v.Category==0||v.Category==2){v.AtB=t;transported++;}
                    completed++;waitingSum+=v.Enter-v.Start;driveSum+=t-v.Enter;
                }
            }
        }

        private void ObserveCongestion(int t) {
            if(noSpaceAtJ){
                if(firstBlockedJ<0)firstBlockedJ=t;
                blockedAtJ++;
            }
            if(noSpaceReverse){
                if(firstReverseBlock<0)firstReverseBlock=t;
                reverseBlock++;
            }
            bool full=false,prop=false,rFull=false,rProp=false;
            for(int p=0;p<net.Count;p++){
                if(cells[net.Strip[p,1]].Crowded){
                    if(p<net.Join)rFull=true;else rProp=true;
                }
                var a=cells[forward[p]];
                if(!a.Crowded)continue;
                if(p>=net.Join)full=true;
                if(p<net.Join)prop=true;
            }
            if(rFull)reverseFull++;
            if(rFull&&rProp)reverseBoth++;
            if(full){spill++;if(earliestSpill<0)earliestSpill=t;}
            if(prop&&full){upstream++;if(spread<0)spread=t;}
            int q=cells[forward[0]].Pad.Count+cells[backward[0]].Pad.Count+cells[net.Branch].Pad.Count;
            approachSeconds+=q;
            queueMax=Math.Max(queueMax,q);
            branchMax=Math.Max(branchMax,cells[net.Branch].Pad.Count);
        }

        internal void Execute(){
            for(int t=0;t<=MaxTime;t++){
                bool ev=scene.Event(t);
                noSpaceAtJ=noSpaceReverse=false;
                if(t>0&&t%Window==0&&t<=End)Decide(t);
                if(t>=End)doors[0].Request=doors[1].Request=0;
                for(int z=0;z<2;z++){
                    doors[z].Step(t,true);
                    doors[z].Check();
                }
                while(issued<cars.Length&&cars[issued].Start<=t){
                    Car v=cars[issued++];cells[v.Route[0]].Request(v);
                }
                // Alternate scan order. A car cannot traverse two links in one tick.
                if((t&1)==0){
                    for(int j=0;j<cells.Length;j++)if(cells[j].Total>0)Move(cells[j],t,ev);
                }else for(int j=cells.Length-1;j>=0;j--)if(cells[j].Total>0)Move(cells[j],t,ev);
                for(int k=0;k<cells.Length;k++){
                    var road=cells[k];
                    while(road.Pad.Count!=0&&road.Take(road.Pad.Peek(),t,scene,ev))road.Pad.Dequeue();
                }
                if(t<End)Sample(t);
                ObserveCongestion(t);
                if(t==scene.End-1){atPeak=completed;jAtPeak=throughGate;bAtPeak=transported;reverseJPeak=reverseAtJ;}
                if(t==End-1){atEnd=completed;servedAtEnd=transported;jAtEnd=throughGate;reverseJEnd=reverseAtJ;}
                if(t>=End&&completed==cars.Length&&!doors[0].Busy&&!doors[1].Busy&&doors[0].Split==2&&doors[1].Split==2){
                    endTrip=t;
                    foreach(var c in cells)Data.Require(c.Total==0&&c.Pad.Count==0&&c.RecordIn==c.RecordOut,"Flow conservation");
                    Data.Require(throughGate==transported,"Junction/receiver mismatch");
                    foreach(var v in cars)Data.Require(v.Finish>=0&&v.Enter>=v.Start&&v.Next==v.Route.Length,"Unfinished route");
                    return;
                }
            }
            throw new Exception("Unfinished "+net.City+" "+scene.Name+" "+rule+" "+completed+"/"+cars.Length);
        }
    }
}
