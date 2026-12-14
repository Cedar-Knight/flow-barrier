// This assembly has no reference to the simulator, evaluator, files, game or camera.
// An observation is a moment over one finite site. Counts have no vehicle identifiers.
using System;

namespace TidalDecision {
    public struct Moment {
        public bool Seen;
        public double Enter,Leave,Speed,Occupancy,Slow,Quality;
        public static Moment Read(double enter,double leave,double speed,double occupancy,double slow,double quality) {
            if(enter<0||leave<0||speed<0||speed>1||occupancy<0||occupancy>1||slow<0||slow>1||quality<0||quality>1||
               double.IsNaN(enter+leave+speed+occupancy+slow+quality)||double.IsInfinity(enter+leave))
                throw new ArgumentException("Invalid detector moments");
            return new Moment{Seen=quality>0,Enter=enter,Leave=leave,Speed=speed,Occupancy=occupancy,Slow=slow,Quality=quality};
        }
    }

    public struct Notice {
        public double In,Out,Fill,Brake,Pressure,Confidence,Room,ExpectedExit,Queue;
        public bool Blocked,Alert,Crawl;
    }
    public struct Pulse {
        // One direction in one district. Positive means the main observed direction.
        public Notice Forward,Backward;
        public int Wanted;
    }
    internal sealed class Balance {
        private double stock,flow,discharge,braking,volume,smoothed,quality;
        private int anomaly,miss,age,slowIntervals;
        private double recentService,lastService,lastRate,recentRate;
        private readonly double[] lag=new double[12];
        private int cursor;
        private static double Clip(double x){return Math.Min(1,Math.Max(0,x));}
        public Notice Update(Moment first,Moment last,double supply,double capacity,double seconds,double observedService,int lanes,bool crawling,
                             double observed,double slow,double speed,int readings,double confidence,int window){
            double reported=readings==0?0:observed/readings;
            double congestion=readings==0?0:slow/readings;
            double v=readings==0?1:speed/readings;
            double incoming=first.Seen?first.Enter:(supply>=0?supply:flow*.86);
            double delay=Math.Min(lag.Length-2,Math.Max(0,seconds/window));
            int shift=(int)delay;
            double frac=delay-shift;
            // The current moment has just ended. Only that window and earlier ones are available.
            lag[cursor]=incoming;
            double delayed=(1-frac)*lag[(cursor+lag.Length-shift)%lag.Length]
                          +frac*lag[(cursor+lag.Length-shift-1)%lag.Length];
            double expected=Math.Min(1.5,Math.Max(0,delayed+Math.Max(0,stock-capacity*.5)/window));
            double outgoing=last.Seen?last.Leave:Math.Min(incoming+stock/window,expected);
            cursor=(cursor+1)%lag.Length;
            // Conservation forecast. Correct drift with an independent occupancy measurement if available.
            double pred=Math.Max(0,Math.Min(capacity,stock+window*(incoming-outgoing)));
            double residual=readings>0?Math.Abs(reported-pred/capacity):0;
            double weight=readings==0?0:Math.Min(.87,.48+.12*readings)*confidence;
            stock=(1-weight)*pred+weight*capacity*reported;
            miss=readings==0?miss+1:0;
            double beta=age++==0?1:.48;
            flow+=beta*(incoming-flow);
            discharge+=beta*(outgoing-discharge);
            double brake=readings>0?Math.Max(congestion,1-v):braking*.83;
            braking+=beta*(brake-braking);
            volume+=beta*(reported-volume);
            double fill=Clip(.55*(stock/capacity)+.45*volume);
            double certainty=readings==0?quality*.61:
                Clip(confidence*(.70+.08*Math.Min(3,readings)+.08*(first.Seen&&last.Seen?1:0))-.15*residual);
            quality=miss>=2?0:certainty;
            // An isolated red can last one window. Compare a full service cycle to demand.
            double service=observedService<0?outgoing:observedService;
            double rate=age>=3?(incoming+lastRate+recentRate)/3:flow;
            double release=age>=3?(service+lastService+recentService)/3:discharge;
            recentService=lastService;lastService=service;
            recentRate=lastRate;lastRate=incoming;
            bool backed=reported>.45&&brake>.42||fill>.62&&braking>.5;
            bool stopped=readings>0&&age>=3&&backed&&release<.17*lanes;
            anomaly=stopped?anomaly+1:0;
            // A slow moving receiver can have almost no stopped traffic. Two consistent
            // observations below 37% of free speed carry a separate veto.
            slowIntervals=crawling?slowIntervals+1:0;
            bool crawl=slowIntervals>=2;
            bool closed=crawl||stopped||reported>.93&&brake>.78&&service<.06||
                         reported>.65&&brake>.57&&release<.22*lanes;
            double load=.55*flow+.45*rate;
            smoothed+=.61*((load+.48*fill*braking+.12*Clip(load-release))-smoothed);
            return new Notice{In=flow,Out=discharge,Fill=fill,Brake=braking,
                Pressure=smoothed,Confidence=quality,Room=Clip(1-Math.Max(fill,reported*.83)),
                Blocked=closed,Crawl=crawl,Alert=crawl||anomaly>=2||stopped&&release<.05,ExpectedExit=expected,Queue=stock*braking};
        }
    }

    internal sealed class District {
        private readonly Balance[] balance={new Balance(),new Balance()};
        private readonly int start,end,zone,window;
        private readonly double[] spaces,times;
        private int held,weak,cooldown,lastWidth,recovery;
        public District(int z,int from,int to,double[] storage,double[] time,int interval){
            zone=z;start=from;end=to;spaces=storage;times=time;window=interval;
        }
        private Notice Estimate(int d,Moment[,] local,Moment gate,double supply,int split){
            double cap=0,seconds=0,occ=0,slow=0,speed=0,quality=0;
            int seen=0;
            double service=-1;
            bool crawl=false;
            Moment first=new Moment(),last=new Moment(),proxy=new Moment();
            for(int i=0;i<end-start;i++){
                int k=d==0?start+i:end-1-i;
                cap+=spaces[k]*(d==0?split:4-split);
                seconds+=times[k];
                var r=local[k-start,d];
                if(!r.Seen)continue;
                if(i==0)first=r;
                if(!proxy.Seen)proxy=r;
                if(i==end-start-1)last=r;
                service=r.Leave;
                if(r.Speed<.37*(1-r.Slow)&&r.Occupancy>.13&&r.Slow<.40)crawl=true;
                occ+=r.Occupancy;slow+=r.Slow;speed+=r.Speed;quality+=r.Quality;seen++;
            }
            if(!first.Seen){
                if(gate.Seen){first=gate;first.Enter=gate.Leave;}
                else if(supply<0)first=proxy;
            }
            if(seen==0&&gate.Seen){occ=gate.Occupancy;slow=gate.Slow;speed=gate.Speed;seen=1;quality=gate.Quality*.66;}
            return balance[d].Update(first,last,supply,Math.Max(1,cap),seconds,service,d==0?split:4-split,crawl,
                      occ,slow,speed,seen,seen>0?quality/seen:0,window);
        }
        public Pulse Observe(Moment[,] local,Moment gate,double supply,int split){
            var missing=new Moment();
            return new Pulse{
                Forward=Estimate(0,local,zone==0?gate:missing,zone==1?supply:-1,split),
                Backward=Estimate(1,local,zone==1?gate:missing,zone==0?supply:-1,split)};
        }

        public int Vote(Pulse here,Pulse neighbour,double side,int current,bool measured){
            var a=here.Forward;var b=here.Backward;
            if(current==0&&lastWidth!=0)recovery=Math.Max(1,45/window);
            lastWidth=current;
            if(recovery>0){recovery--;held=weak=0;return 0;}
            if(!measured||Math.Min(a.Confidence,b.Confidence)<.42){
                held=weak=0;return 0;
            }
            // A neighbour sends only aggregate pressure, available receiving space and confidence.
            var ahead=neighbour.Forward; var behind=neighbour.Backward;
            double main=a.Pressure,opposing=b.Pressure;
            if(zone==1)main=Math.Max(main,.80*ahead.Pressure+Math.Min(.25,.60*side));
            if(zone==0)opposing=Math.Max(opposing,.80*behind.Pressure);
            bool wantsIn=main>=opposing;
            double major=wantsIn?main:opposing,minor=wantsIn?opposing:main;
            int sign=wantsIn?1:-1;
            Notice recv=zone==0?ahead:behind;
            bool feeds=(zone==0)==wantsIn;
            bool hold=current==sign;
            // If demand points through the shared junction the next zone must consent.
            bool unavailable=feeds&&(recv.Confidence<.42||recv.Room<.16||recv.Blocked);
            var recipient=wantsIn?a:b;var donor=wantsIn?b:a;
            bool donorRisk=donor.Fill>(hold?.62:.42) || donor.In>(hold?.40:.28);
            // A simultaneous service collapse at the common junction may starve the
            // opposing stream even at low demand. Restore its width for a full cycle.
            bool collapse=donor.Alert||recipient.Alert&&donor.Pressure>.08||feeds&&recv.Crawl;
            if(collapse)cooldown=3;
            else if(cooldown>0)cooldown--;
            if(cooldown>0){held=weak=0;return 0;}
            if(hold){
                // Keep an existing allocation through a single red/drop in flow. Releasing it
                // would itself close a lane, so do not confuse hold with a new transfer.
                bool weakDemand=major<.42||major-minor<.12||minor>major*.80;
                weak=weakDemand?weak+1:0;
                if(!donorRisk&&weak<3){held=sign*2;return sign;}
            }
            weak=0;
            bool eligible=!hold&&!unavailable&&!recipient.Blocked&&!donorRisk&&major>.625&&
                major-minor>.32&&minor<major*.50;
            if(!eligible){held=0;return 0;}
            held=held*sign>0?held+sign:sign;
            return Math.Abs(held)>=2?sign:0;
        }
    }

    public sealed class PairController {
        private readonly District[] agents;
        private readonly int n,j;
        private readonly Moment[][,] parts;
        private double side;
        public Pulse West{get;private set;}
        public Pulse East{get;private set;}
        public double Side{get{return side;}}
        public PairController(double[] storage,double[] seconds,int split,int window){
            n=storage.Length;j=split;
            for(int k=0;k<n;k++)if(!(storage[k]>0)||double.IsInfinity(storage[k]))throw new ArgumentException("Storage");
            if(j<=0||j>=n||seconds.Length!=n||window<=0)throw new ArgumentException("Invalid detector layout");
            for(int k=0;k<n;k++)if(!(seconds[k]>0)||double.IsInfinity(seconds[k]))throw new ArgumentException("Time");
            var space=(double[])storage.Clone();var t=(double[])seconds.Clone();
            agents=new[]{new District(0,0,j,space,t,window),new District(1,j,n,space,t,window)};
            parts=new Moment[][,]{new Moment[j,2],new Moment[n-j,2]};
        }
        public void Observe(Moment[,] sites,int west,int east){
            if(sites.GetLength(0)!=n+3||sites.GetLength(1)!=2)throw new ArgumentException("Site dimensions");
            if(west<1||west>3||east<1||east>3)throw new ArgumentException("Invalid lane count");
            bool haveWest=false,haveEast=false;
            for(int k=0;k<n;k++){
                for(int d=0;d<2;d++)parts[k<j?0:1][k<j?k:k-j,d]=sites[k+3,d];
                if(sites[k+3,0].Seen&&sites[k+3,1].Seen){
                    if(k<j)haveWest=true;else haveEast=true;
                }
            }
            side=sites[2,0].Seen?.58*side+.42*sites[2,0].Leave:.82*side;
            // Each neighbour reports its discharge. A measured post-merge entry already
            // contains turning traffic, so never add the branch a second time.
            var fromWest=parts[0][j-1,0];
            var fromEast=parts[1][0,1];
            double eastIn=fromWest.Seen?fromWest.Leave+side:-1;
            double westIn=fromEast.Seen?fromEast.Leave:-1;
            Pulse a=agents[0].Observe(parts[0],sites[0,0],westIn,west);
            Pulse b=agents[1].Observe(parts[1],sites[1,1],eastIn,east);
            a.Wanted=agents[0].Vote(a,b,side,west-2,haveWest);
            b.Wanted=agents[1].Vote(b,a,side,east-2,haveEast);
            if(a.Wanted*b.Wanted<0)a.Wanted=b.Wanted=0;
            // An upstream loan must not push traffic at an unobserved, full or opposite neighbour.
            if(a.Wanted*(east-2)<0||a.Wanted>0&&west!=3&&(b.Forward.Room<.16||!haveEast))a.Wanted=0;
            if(b.Wanted*(west-2)<0||b.Wanted<0&&east!=1&&(a.Backward.Room<.16||!haveWest))b.Wanted=0;
            // Avoid an isolated expansion beyond a quiet upstream approach.
            if(b.Wanted>0&&east==2&&west==2&&a.Wanted==0&&b.Forward.Pressure<.83)b.Wanted=0;
            if(a.Wanted<0&&west==2&&east==2&&b.Wanted==0&&a.Backward.Pressure<.83)a.Wanted=0;
            West=a;East=b;
        }
    }
}
