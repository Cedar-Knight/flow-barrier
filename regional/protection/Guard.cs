// Optional second-stage veto. Only the two anonymous neighbour bulletins are
// available. The unchanged pair controller, widths and all interlocks are reused.
using System;

namespace TidalDecision {
    internal sealed class Reserve {
        private double smooth;
        private int cooldown,age;
        private static double Larger(double a,double b){return Math.Max(a,b);}
        public bool Veto(Notice source,Notice sink,bool open,double rate){
            // Consider demand at both ends, including the stored queue in a red phase.
            // The pulse rates are already filtered. Use a second, slower estimate
            // to stop a single gap from advertising spare capacity.
            double flux=.65*source.In+.35*sink.In;
            smooth+= (age++==0?1.0:.27)*(flux-smooth);
            double pressure=Larger(source.Fill*source.Brake,sink.Fill*sink.Brake);
            bool stopped=source.Blocked||sink.Blocked||source.Alert||sink.Alert||
                source.Confidence<.42||sink.Confidence<.42||pressure>.23;
            if(stopped)cooldown=4;
            else if(cooldown>0)cooldown--;
            if(rate<=0)return false;
            return cooldown>0||age<4||smooth>rate+(open?.045:0)||
                     pressure>(open?.14:.065)||flux>rate+.105;
        }
    }

    public sealed class GuardedPair {
        private readonly PairController original;
        private readonly Reserve forward=new Reserve(),backward=new Reserve();
        private readonly double allowance=GuardSetting.Rate;
        private readonly int span=GuardSetting.Span;
        public Pulse West{get;private set;}
        public Pulse East{get;private set;}
        public GuardedPair(double[] storage,double[] seconds,int split,int window){
            original=new PairController(storage,seconds,split,window);
        }
        public void Observe(Moment[,] sites,int west,int east){
            original.Observe(sites,west,east);
            var w=original.West;var e=original.East;
            bool keepIn=forward.Veto(w.Forward,e.Forward,west==1||east==1,allowance);
            bool keepOut=backward.Veto(e.Backward,w.Backward,west==3||east==3,allowance);
            if((w.Wanted>0&&keepOut)||(w.Wanted<0&&keepIn)||w.Wanted*span<0)w.Wanted=0;
            if((e.Wanted>0&&keepOut)||(e.Wanted<0&&keepIn)||e.Wanted*span>0)e.Wanted=0;
            West=w;East=e;
        }
    }
}
