#if !COUNT_REFERENCE
#error This file is for the separate non-image reference build only.
#endif
using System;
using System.IO;
namespace TidalSight {
    // Every physical car has to cross both loop edges on this closed test
    // strip. No ramps, service entries, lane changes or early departures.
    // The exit crossing therefore completes one passage. Assert these
    // conditions separately from reference.csv and the trip ledger.
    internal sealed class FixedCounters {
        internal bool Ready {get{return true;}}
        private readonly int[,] enter=new int[5,2],leave=new int[5,2];
        private readonly int[,] dwell=new int[5,2],stopped=new int[5,2];
        private readonly double[,] distance=new double[5,2];
        private readonly CounterWindow[] messages=new CounterWindow[5];
        private int size;
        private bool single;
        internal void Begin(bool one){
            single=one;size=Profile.Count(one);
            Array.Clear(messages,0,messages.Length);
            Reset();
        }
        private void Reset(){
            foreach(var a in new Array[]{enter,leave,dwell,stopped,distance})Array.Clear(a,0,a.Length);
        }
        internal void Observe(float before,float now,int direction,float oneCycleAgo){
            if(Math.Abs(before)>79||Math.Abs(now)>79)return;
            int d=direction;
            // PassengerCarAI refreshes GetLastFramePosition every 16
            // ticks. Adjacent equal values do not imply a stopped car.
            float step=(now-oneCycleAgo)/16f;
            for(int j=0;j<size;j++){
                float at=Profile.At(single,j);
                float prev=before-at,x=now-at;
                if(d==0){
                    if(prev<20&&x>=20)enter[j,d]++;
                    if(prev<30&&x>=30)leave[j,d]++;
                }else{
                    if(prev>30&&x<=30)enter[j,d]++;
                    if(prev>20&&x<=20)leave[j,d]++;
                }
                if(x<14||x>=40)continue;
                dwell[j,d]++;
                if(Math.Abs(step)<.10f)stopped[j,d]++;
                distance[j,d]+=Math.Min(1,Math.Abs(step)/.55);
            }
        }
        internal void Close(int time){
            if(time==0)return;
            if(time%128!=0)throw new Exception("Wrong physical counter period");
            for(int j=0;j<size;j++){
                float[] v=new float[18];
                v[0]=128;v[1]=128;v[2]=1;
                for(int d=0;d<2;d++){
                    int k=3+7*d;
                    v[k]=leave[j,d];
                    v[k+1]=enter[j,d];
                    v[k+2]=leave[j,d];
                    int m=dwell[j,d];
                    v[k+3]=m/128f;
                    v[k+4]=m==0?0:stopped[j,d]/(float)m;
                    v[k+5]=m==0?1:(float)(distance[j,d]/m);
                    v[k+6]=m==0?0:1;
                }
                messages[j]=new CounterWindow(time,v);
            }
            Reset();
        }
        internal CounterWindow Totals(int round,int site){return messages[site];}
    }

    // The hidden counter build does not contain the optical transport or any
    // camera renderer. Reuse the game road, traffic, UI timing and interlock.
    public sealed partial class Host {
        private FixedCounters optics;
        private bool picture,large;
        private int displayed;
        private void SetupOptics(){
            if(!File.Exists(FileAt("physical-counters.txt"))||
               !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("TIDAL_OPTICAL_HOST")))
                throw new Exception("Only the isolated counter harness can launch this test");
            Profile.Read();
            optics=new FixedCounters();
            Log("Physical counters ready. Non-image control reference.");
        }
        private void Enlarge(){large=!large;}
        private void Viewfinder(){}
        private void Mounts(bool running){}
        private void CloseOptics(){}
    }
}
