using System;
using System.IO;
using ColossalFramework;

namespace TidalSight {
    internal sealed partial class RoadRun {
        private OpticalPipe sensor;
        private OpticalPolicy policy;
        private int startFrame;
        private const int Interval=128;
        private int westIn,westOut,eastIn,eastOut;
        internal RoadRun(OpticalPipe source){sensor=source;}

        private void BeginOptics(){
            policy=new OpticalPolicy();
            startFrame=checked((int)Singleton<SimulationManager>.instance.m_currentFrameIndex);
            westIn=westOut=eastIn=eastOut=0;
        }
        private void ScorePosition(int frame,int trip,int direction,float x,float z){
            // Evaluator output only. The child sees no filename, trip number,
            // direction, world position or admission log.
            if(Math.Abs(x)>79)return;
            moments.WriteLine(frame+","+trip+","+direction+","+x.ToString("R",Host.Inv)+","+z.ToString("R",Host.Inv));
        }
        private static string F(double x){return x.ToString("R",Host.Inv);}
        private static string Stamp(CounterWindow w){return w==null?"":F(w.At);}
        private static string Region(Advice v){
            return (v.Valid?1:0)+","+v.Desired+","+v.Level+","+F(v.Forward)+","+F(v.Backward)+","+
                   F(v.ForwardRoom)+","+F(v.BackwardRoom)+","+F(v.Confidence);
        }
        private void OpticalStep(Test a){
            // Read aggregate messages only. The road width and pending closure
            // are the actuator's own state. End-of-run restoration is separate.
            if(time%Interval!=0)return;
            int n=Profile.Count(singleCamera);
            var input=new CounterWindow[n];
            for(int j=0;j<n;j++){
                var delivered=sensor.Totals(round,j);
                // The render clock can be a few ticks ahead during recovery.
                // Drop early exposure stamps before either logging or voting.
                if(delivered!=null&&delivered.At<=time)input[j]=delivered;
            }
            var w=input[0];
            var e=singleCamera?null:input[1];
            int pick=policy.EvaluateArray(time,a.current,a.close>=0,input);
            westIn=w==null?0:w.Crossed(0);westOut=w==null?0:w.Crossed(1);
            eastIn=e==null?0:e.Crossed(0);eastOut=e==null?0:e.Crossed(1);
            a.target=OpticalPolicy.Command(pick,a.current,a.close<0?0:a.delta,cancel||time>=Stage.End);
            string extra=n==5?Stamp(input[2])+","+Stamp(input[3])+","+Stamp(input[4]):",,";
            offers.WriteLine(time+","+Stamp(w)+","+Stamp(e)+","+Region(policy.West)+","+Region(policy.East)+","+extra);
            decisions.WriteLine(time+","+a.current+","+(a.close>=0?1:0)+","+(policy.Usable?1:0)+","+
                pick+","+a.target+","+(cancel?"cancel":time>=Stage.End?"end":a.close>=0?"hold":"sensor"));
        }
        private void Status(Snapshot s){
            s.StartFrame=startFrame;
            s.West=policy.West.Desired;s.East=policy.East.Desired;s.Seen=policy.Usable;
            s.WestIn=westIn;s.WestOut=westOut;s.EastIn=eastIn;s.EastOut=eastOut;
            s.WestPressure=(float)(policy.West.Forward-policy.West.Backward);
            s.EastPressure=(float)(policy.East.Forward-policy.East.Backward);
        }
    }
}
