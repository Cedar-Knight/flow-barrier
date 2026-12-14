// Pure controller. No Unity, vehicle ledger, route, schedule or filesystem dependency.
using System;

namespace TidalSight {
    internal sealed class CounterWindow {
        internal readonly double At;
        internal readonly float[] Values;
        internal CounterWindow(double at,float[] data){
            if(data==null||data.Length!=18||double.IsNaN(at)||double.IsInfinity(at)||at<0)
                throw new ArgumentException("Camera totals");
            foreach(float v in data)if(float.IsNaN(v)||float.IsInfinity(v))throw new ArgumentException("Invalid totals");
            for(int d=0;d<2;d++){
                int i=3+d*7;
                for(int k=i;k<i+3;k++)if(data[k]<0||data[k]!=Math.Floor(data[k])||data[k]>128)
                    throw new ArgumentException("Invalid count");
                if(data[i+3]<0||data[i+3]>64)throw new ArgumentException("Invalid stock");
                for(int k=i+4;k<i+7;k++)if(data[k]<0||data[k]>1.00001f)throw new ArgumentException("Invalid fraction");
            }
            if(data[0]<0||data[0]>128.001f||data[1]<0||data[1]>data[0]+.001f||data[2]<0)
                throw new ArgumentException("Invalid exposure");
            At=at;Values=(float[])data.Clone();
        }
        internal bool Valid(double now){
            return now>=At&&now-At<=28&&Values[1]>=104&&Values[2]<=21&&Values[17]>=0;
        }
        internal int Crossed(int d){return (int)Values[3+7*d];}
    }

    internal struct Advice {
        internal int Desired,Level;
        internal double Forward,Backward,ForwardRoom,BackwardRoom,Confidence;
        internal bool Valid;
    }

    internal sealed class LocalDemand {
        private double a,b;
        private bool warmed;
        private int trend;
        private double last=-1;
        private static double Room(float[] w,int i,int lanes){
            return Math.Max(0,1-w[i+3]*(.45+.55*w[i+4])/(4*lanes));
        }
        private static double Load(float[] w,int i){
            // Through traffic has the most weight. Single line crossings make
            // a shorter contribution, with a stock term for a standing queue.
            return .60*w[i]+.20*(w[i+1]+w[i+2])+w[i+3]*(.45+1.1*w[i+4]);
        }
        internal Advice Observe(double now,CounterWindow sample,int width,bool moving){
            var r=new Advice();
            if(sample==null||!sample.Valid(now)||sample.At<=last){
                trend=0;warmed=false;return r;
            }
            last=sample.At;
            float[] w=sample.Values;
            double weight=warmed?.68:1.0;
            a=(1-weight)*a+weight*Load(w,3);
            b=(1-weight)*b+weight*Load(w,10);
            warmed=true;
            r.Valid=true;
            r.Forward=a;r.Backward=b;
            r.ForwardRoom=Room(w,3,width);r.BackwardRoom=Room(w,10,4-width);
            r.Confidence=w[1]/128.0*Math.Max(0,1-(now-last)/64.0);
            if(moving){trend=0;return r;}
            double gap=Math.Abs(a-b);
            int wanted=0;
            if(width==2){
                if(Math.Max(a,b)>=2.75&&gap>=1.65&&gap>=.32*(a+b)&&Math.Min(a,b)<2.05)
                    wanted=a>b?1:-1;
            }else{
                bool keep=(width==3?a:b)>(width==3?b:a)+1.0&&
                         (width==3?b:a)<2.5;
                wanted=keep?width-2:0;
            }
            r.Desired=wanted;
            int change=wanted-(width-2);
            if(change==0)trend=0;
            else trend=trend*change>0?trend+change:change;
            r.Level=trend;
            return r;
        }
    }

    internal sealed class OpticalPolicy {
        private readonly LocalDemand west=new LocalDemand(),east=new LocalDemand();
        internal Advice West,East;
        internal bool Usable;
        internal int Target=2;
        // Stopping a transfer requires the independent interlock, not an
        // optical fluctuation. During movement, Evaluate returns today's width.
        // Latch the width already authorised until the actuator has opened.
        internal static int Command(int request,int width,int pending,bool restore){
            if(request<1||request>3||width<1||width>3||Math.Abs(pending)>1||
               width+pending<1||width+pending>3)throw new ArgumentException("Actuator state");
            if(restore)return 2;
            return pending==0?request:width+pending;
        }
        private readonly LocalDemand[] interior={new LocalDemand(),new LocalDemand(),new LocalDemand()};
        internal int EvaluateArray(int time,int width,bool moving,CounterWindow[] readings){
            if(readings.Length==1)return Evaluate(time,width,moving,readings[0],null,true);
            if(readings.Length==2)return Evaluate(time,width,moving,readings[0],readings[1],false);
            if(readings.Length!=5||width<1||width>3)throw new ArgumentException("Camera rig");
            // Same per-site estimator as the one and two location trials.
            // A local ballot requires two consecutive votes. A chain of five
            // tolerates at most one abstention. The receiving end must confirm
            // space, and a contrary recommendation prevents a new loan.
            West=west.Observe(time,readings[0],width,moving);
            East=east.Observe(time,readings[1],width,moving);
            int live=0,left=0,right=0,rejectLeft=0,rejectRight=0,release=0;
            for(int j=0;j<5;j++){
                Advice v=j==0?West:j==1?East:interior[j-2].Observe(time,readings[j],width,moving);
                if(!v.Valid)continue;
                live++;
                if(v.Desired>0)rejectLeft++;
                if(v.Desired<0)rejectRight++;
                if(Math.Abs(v.Level)<2)continue;
                if(v.Desired==0)release++;
                if(v.Confidence<.5)continue;
                if(v.Desired>0)right++;
                if(v.Desired<0)left++;
            }
            Usable=live>=4;
            Target=width;
            if(!Usable||moving)return Target;
            if(width!=2){if(release>=3)Target=2;return Target;}
            if(right>=4&&rejectRight==0&&East.Valid&&East.Confidence>=.5&&East.ForwardRoom>=.2)Target=3;
            if(left>=4&&rejectLeft==0&&West.Valid&&West.Confidence>=.5&&West.BackwardRoom>=.2)Target=1;
            return Target;
        }
        internal int Evaluate(int time,int width,bool moving,CounterWindow first,CounterWindow second,bool single){
            if(width<1||width>3)throw new ArgumentOutOfRangeException("width");
            West=west.Observe(time,first,width,moving);
            East=single?new Advice():east.Observe(time,second,width,moving);
            Usable=West.Valid&&(single||East.Valid);
            Target=width;
            if(!Usable||moving)return Target;
            int delta=West.Desired-(width-2);
            if(width!=2){
                bool expired=Math.Abs(West.Level)>=2||(!single&&Math.Abs(East.Level)>=2);
                if(expired)Target=2;
                return Target;
            }
            if(delta==0||Math.Abs(West.Level)<2||West.Confidence<.50)return Target;
            if(!single){
                // One continuous strip. Only aggregated local recommendations
                // and the receiving end's room can extend a loan through it.
                if(East.Desired!=West.Desired||East.Confidence<.50||Math.Abs(East.Level)<2)return Target;
                if((delta>0?East.ForwardRoom:West.BackwardRoom)<.2)return Target;
            }
            Target=width+delta;
            return Target;
        }
    }
}
