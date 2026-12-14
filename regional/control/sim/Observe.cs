using System;
using System.Collections.Generic;
using TidalDecision;

namespace TidalRegion {
    // No object reference, identifier, requested route or future departure is sent to a controller.
    internal sealed class Station {
        public double Occupied,Speed,Stopped,Count,Capacity;
        public void Collect(int n,int slow,int capacity,double speed) {
            Occupied+=(double)n/capacity;
            Count+=n;Stopped+=slow;Capacity+=capacity;
            // Each car travels at a constant fraction of nominal speed until queuing.
            Speed+=speed*n;
        }
        public Moment Close(int entries,int leaves) {
            var r=Moment.Read(entries/(double)Run.Window,leaves/(double)Run.Window,
                              Count>0?Speed/Count:1,Math.Min(1,Occupied/Run.Window),
                              Stopped/Math.Max(1,Count),1);
            Occupied=Speed=Stopped=Count=Capacity=0;
            return r;
        }
    }

    internal sealed partial class Run {
        private readonly Moment[,] full,limited;
        private readonly Station[,] sites;
        private readonly bool[] keep;
        private readonly int[] pad;
        private readonly PairController regional;
        private readonly Scorer audit;
        private readonly int limit,lost;
        private int oldVote;
        private readonly bool record;
        internal readonly List<string> readings=new List<string>();

        internal Run(Layout network,Scenario job,string strategy,int transfer,bool trace) {
            net=network;scene=job;rule=strategy;duration=transfer;record=trace;
            Data.Require(duration>0&&duration<150,"Bad transfer duration");
            cells=Array.ConvertAll(net.Roads,s=>new Cell(s));
            doors=new Interlock[2];
            for(int z=0;z<doors.Length;z++)doors[z]=new Interlock(z,net,cells,transfer,changes.Add);
            int id=0;
            cars=Array.ConvertAll(scene.Demand,t=>new Car(id++,t,net));
            forward=net.Paths[0];backward=net.Paths[1];
            pad=new[]{forward[0],backward[0],net.Branch};
            int n=net.Count+3;
            full=new Moment[n,2];limited=new Moment[n,2];keep=new bool[n];
            sites=new Station[n,2];
            for(int k=0;k<n;k++)for(int d=0;d<2;d++)sites[k,d]=new Station();
            if(rule=="fixed"||rule=="clock")limit=0;
            else if(rule=="local"){limit=2;keep[0]=keep[1]=true;}
            else {
                bool random=rule.StartsWith("rand",StringComparison.Ordinal);
                bool road=rule.StartsWith("road",StringComparison.Ordinal)||rule.StartsWith("draw",StringComparison.Ordinal);
                bool dense=rule=="all"||rule=="dense";
                Data.Require(dense||road||random||rule.StartsWith("topo",StringComparison.Ordinal),"Unknown strategy");
                int[] order=random||rule.StartsWith("draw",StringComparison.Ordinal)?scene.Shuffle:net.Order;
                if(road)order=Array.FindAll(order,x=>x>=3);
                limit=dense?n:rule=="roadAll"?net.Count:Data.Num(rule.Substring(4));
                Data.Require(limit<=order.Length&&limit>0,"Site budget");
                for(int k=0;k<limit;k++)keep[order[k]]=true;
            }
            lost=Array.Find(scene.Shuffle,x=>x>=3);
            double[] spaces=Array.ConvertAll(net.Storage,x=>(double)x);
            double[] seconds=Array.ConvertAll(net.Seconds,x=>(double)x);
            regional=new PairController(spaces,seconds,net.Join,Window);
            audit=new Scorer(net,scene,spaces,seconds);
        }

        private void Sample(int t){
            for(int p=0;p<2;p++){
                int n=Math.Min(10,cells[pad[p]].Pad.Count);
                sites[p,p].Collect(n,n,10,n==0?1:0);
            }
            var side=cells[net.Branch];
            double speed;
            int stalled=side.ReadSensor(t,out speed);
            sites[2,0].Collect(side.Total,stalled,side.Storage,speed);
            for(int p=0;p<net.Count;p++)for(int d=0;d<2;d++){
                var c=cells[net.Strip[p,d]];
                int slow=c.ReadSensor(t,out speed);
                sites[p+3,d].Collect(c.Total,slow,c.Storage,speed);
                audit.Truth(c.S.Zone,d,c.Total,c.Storage,slow);
            }
        }

        private void Read(int t){
            for(int k=0;k<2;k++){
                var c=cells[pad[k]];
                full[k,k]=sites[k,k].Close(c.PendingIn,c.PendingOut);
                c.PendingIn=c.PendingOut=0;
            }
            var side=cells[net.Branch];
            full[2,0]=sites[2,0].Close(side.Entered,side.Turning);
            side.Entered=side.Left=side.Turning=0;
            for(int p=0;p<net.Count;p++)for(int d=0;d<2;d++){
                Cell c=cells[net.Strip[p,d]];
                full[p+3,d]=sites[p+3,d].Close(c.Entered,c.Left);
                c.Entered=c.Left=0;
            }
            bool outage=rule!="dense"&&scene.Drop>0&&t>scene.Onset&&t<=scene.Onset+scene.Drop*Window;
            for(int k=0;k<keep.Length;k++)for(int d=0;d<2;d++){
                bool live=keep[k]&&(!outage||k!=lost);
                limited[k,d]=live?full[k,d]:new Moment();
                if(record&&limited[k,d].Seen){
                    var m=limited[k,d];
                    readings.Add(t+","+k+","+d+","+Data.Precise(m.Enter)+","+Data.Precise(m.Leave)+","+
                                 Data.Precise(m.Speed)+","+Data.Precise(m.Occupancy)+","+Data.Precise(m.Slow));
                }
            }
        }

        // Adaptation of the 1.0 entry-count rule, using 15 model seconds and ten visible
        // queue positions. This is a comparator, not the original game executable.
        private int Local(){
            Moment a=limited[0,0],b=limited[1,1];
            if(!a.Seen||!b.Seen)return 0;
            double x=Math.Round(a.Enter*Window),y=Math.Round(b.Enter*Window);
            if(oldVote==1)return y<=4&&(x>=6||a.Occupancy>0)?1:0;
            if(oldVote==-1)return x<=4&&(y>=6||b.Occupancy>0)?-1:0;
            if(x>=8&&y<=3&&x>=3*y&&b.Occupancy==0)return 1;
            if(y>=8&&x<=3&&y>=3*x&&a.Occupancy==0)return -1;
            return 0;
        }

        private void Decide(int t) {
            Read(t);
            int w=doors[0].Split,e=doors[1].Split;
            int a=0,b=0;
            if(t<End){
                if(rule=="clock")a=b=t>=240&&t<780?scene.Plan:0;
                else if(rule=="local"){oldVote=Local();a=b=oldVote;}
                else if(rule!="fixed"){
                    regional.Observe(limited,w,e);
                    a=regional.West.Wanted;b=regional.East.Wanted;
                    // A pending earlier transfer can still have the other sign.
                    if(doors[1].Busy&&a*(doors[1].Target-2)<0)a=0;
                    if(doors[0].Busy&&b*(doors[0].Target-2)<0)b=0;
                }
            }else if(rule!="fixed"&&rule!="local"&&rule!="clock")regional.Observe(limited,w,e);
            doors[0].Request=a;doors[1].Request=b;
            bool paired=rule!="fixed"&&rule!="clock"&&rule!="local";
            audit.Score(t,full,regional.West,regional.East,w,e,
                        paired?regional.West.Wanted:a,paired?regional.East.Wanted:b,a,b,record);
        }
    }

    // Observer only. Its outputs are never read by demand estimation or actuation.
    internal sealed class Scorer {
        private readonly PairController dense;
        private readonly Layout net;
        private readonly Scenario scene;
        private readonly double[] n=new double[4],capacity=new double[4],stopped=new double[4];
        private readonly double[] total=new double[4];
        public int Votes,Equal,Request,Recall,Alarms,FalseAlarm,FirstAlert=-1,OpenTicks,PairTicks;
        public int ExitSamples,AlertsInEpisode,Starts,FirstNewAlert=-1;
        private bool priorAlert;
        public double FillError,EntryError,ExitError,QueueError;
        public readonly List<string> Log=new List<string>();
        public Scorer(Layout map,Scenario job,double[] space,double[] seconds) {
            net=map;scene=job;
            dense=new PairController(space,seconds,net.Join,Run.Window);
        }
        public void Truth(int z,int d,int cars,int space,int slow) {
            int i=2*z+d;
            n[i]+=cars;capacity[i]+=space;stopped[i]+=slow;
        }
        private void Compare(int z,int d,Notice estimate,Moment[,] field) {
            int i=2*z+d;
            int start=z==0?0:net.Join,end=z==0?net.Join:net.Count;
            int first=d==0?start:end-1,last=d==0?end-1:start;
            double fill=n[i]/capacity[i];
            double input=field[first+3,d].Enter;
            double output=field[last+3,d].Leave;
            FillError+=Math.Abs(estimate.Fill-fill);
            EntryError+=Run.Window*Math.Abs(estimate.In-input);
            ExitError+=Run.Window*Math.Abs(estimate.ExpectedExit-output);
            QueueError+=Math.Abs(estimate.Queue-stopped[i]/Run.Window);
            total[i]=fill;
            n[i]=capacity[i]=stopped[i]=0;
            ExitSamples++;
        }
        public void Score(int t,Moment[,] field,Pulse west,Pulse east,int w,int e,int a,int b,int committedWest,int committedEast,bool record){
            dense.Observe(field,w,e);
            Compare(0,0,west.Forward,field);Compare(0,1,west.Backward,field);
            Compare(1,0,east.Forward,field);Compare(1,1,east.Backward,field);
            int ra=dense.West.Wanted,rb=dense.East.Wanted;
            if(t<Run.End){
                Votes+=2;Equal+=(a==ra?1:0)+(b==rb?1:0);
                Request+=(ra!=0?1:0)+(rb!=0?1:0);
                Recall+=(ra!=0&&a==ra?1:0)+(rb!=0&&b==rb?1:0);
                if(a!=0||b!=0)OpenTicks++;
                if(a!=0&&a==b)PairTicks++;
            }
            bool alert=west.Forward.Alert||west.Backward.Alert||east.Forward.Alert||east.Backward.Alert;
            if(alert){
                Alarms++;
                if(!priorAlert)Starts++;
                if(scene.Onset>=0&&t>scene.Onset&&t<=scene.Until){
                    AlertsInEpisode++;
                    if(FirstAlert<0)FirstAlert=t;
                    if(!priorAlert&&FirstNewAlert<0)FirstNewAlert=t;
                }else FalseAlarm++;
            }
            priorAlert=alert;
            if(record)Log.Add(t+","+w+","+e+","+a+","+b+","+ra+","+rb+","+committedWest+","+committedEast+","+
                Data.F(west.Forward.Pressure)+","+Data.F(west.Backward.Pressure)+","+
                Data.F(east.Forward.Pressure)+","+Data.F(east.Backward.Pressure)+","+
                Data.F(west.Forward.Confidence)+","+Data.F(east.Forward.Confidence)+","+
                Data.F(west.Forward.Fill)+","+Data.F(east.Forward.Fill)+","+Data.F(total[0])+","+Data.F(total[2])+","+(alert?1:0));
        }
    }
}
