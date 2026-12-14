using System;
using System.IO;
using TidalDecision;

namespace TidalBarrier {
    // Detection covers two 24 m intervals on the moving-barrier road. A driver is
    // represented at the detector by two consecutive positions and its direction.
    // The control assembly receives rates, speed, occupancy and the stopped share.
    internal sealed class Detectors {
        internal const int Interval=128,Window=5;
        internal const float Center=52f,Range=12f;
        internal const double FreeMotion=.55;
        internal readonly int[,] In=new int[2,2],Out=new int[2,2];
        private readonly int[,] arrivals=new int[2,2],departures=new int[2,2],active=new int[2,2],halt=new int[2,2];
        private readonly double[,] velocity=new double[2,2],occupancy=new double[2,2];
        private readonly Moment[,] field=new Moment[5,2];
        private readonly PairController districts=new PairController(new double[]{4,4},new double[]{1.8,1.8},1,Window);
        internal int West,East,Target=2;
        internal bool Seen;
        internal float WestPressure,EastPressure;
        internal void Observe(float before,float current,int direction,int split){
            float sign=direction==0?1:-1;
            for(int k=0;k<2;k++){
                float origin=k==0?-Center:Center;
                float prior=sign*(before-origin),now=sign*(current-origin);
                if(prior< -Range&&now>= -Range)arrivals[k,direction]++;
                if(prior<Range&&now>=Range)departures[k,direction]++;
                if(now< -Range||now>=Range)continue;
                active[k,direction]++;
                double v=Math.Max(0,now-prior);
                if(v<.10)halt[k,direction]++;
                velocity[k,direction]+=Math.Min(1,v/FreeMotion);
                int lanes=direction==0?split:4-split;
                occupancy[k,direction]+=1.0/(lanes*4);
            }
        }
        internal void Close(int time,int width,StreamWriter output){
            if(time<=0||time%Interval!=0)return;
            for(int k=0;k<2;k++)for(int d=0;d<2;d++){
                In[k,d]=arrivals[k,d];Out[k,d]=departures[k,d];
                int n=active[k,d];
                double sp=n==0?1:velocity[k,d]/n;
                double occ=Math.Min(1,occupancy[k,d]/Interval);
                double stop=n==0?0:(double)halt[k,d]/n;
                field[3+k,d]=Moment.Read((double)In[k,d]/Window,(double)Out[k,d]/Window,sp,occ,stop,1);
                output.WriteLine(time+","+k+","+d+","+width+","+In[k,d]+","+Out[k,d]+","+
                    sp.ToString("G17",Host.Inv)+","+occ.ToString("G17",Host.Inv)+","+stop.ToString("G17",Host.Inv));
                arrivals[k,d]=departures[k,d]=active[k,d]=halt[k,d]=0;
                velocity[k,d]=occupancy[k,d]=0;
            }
            districts.Observe(field,width,width);
            West=districts.West.Wanted;East=districts.East.Wanted;
            WestPressure=(float)(districts.West.Forward.Pressure-districts.West.Backward.Pressure);
            EastPressure=(float)(districts.East.Forward.Pressure-districts.East.Backward.Pressure);
            // The demo's three native road segments are one physical reversible strip.
            // Neither detector can independently authorize a partial opposing movement.
            Target=West==East?2+West:2;
            Seen=true;
        }
    }
}
