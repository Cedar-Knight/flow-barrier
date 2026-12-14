using System;
using System.Collections.Generic;
using UnityEngine;

namespace TidalBarrier {
    // Coordinates are only valid for the built-in Fix the Traffic scenario.
    internal static class Stage {
        internal static readonly Vector3 Origin=new Vector3(-28f,284.8f,-748f);
        internal const float Pitch=5.0f, Separation=41f;
        internal const int WarmUp=192, Rise=512, Ease=3072, End=5376;
        internal const int TruckTime=576, Clear=128, Finish=150, Exit=165, StopAt=End+6144;
        internal const float EntryGap=6f;
        internal const int HistoryStep=32, HistoryCount=StopAt/HistoryStep+1;
        internal static int TransferTime(bool truck){return truck?TruckTime:Articulation.Steps;}
        internal static float Middle(int road) { return road==0 ? Separation/2f : -Separation/2f; }
        internal static float Lane(int road,int index) { return Middle(road)+(index-1.5f)*Pitch; }
        internal static int Physical(int channel) { return channel<3 ? channel : 6-channel; }
        internal static float Median(int allocation) { return Pitch*(allocation-2); }
        internal static float Ease01(float t){ t=Mathf.Clamp01(t);return t*t*(3f-2f*t); }
        internal static float Front(float time,bool returning) {
            float x=-108f+216f*Mathf.Clamp01(time);
            return returning ? -x:x;
        }
        internal static float Slide(float x,float time,bool returning) {
            float d=Front(time,returning)-x;
            return Ease01(((returning?-d:d)+8f)/16f);
        }
        internal static float Barrier(float x,Snapshot s) {
            return Mathf.Lerp(Median(s.Split),Median(s.Next),Slide(x,s.Motion,s.Next==2));
        }
    }

    internal enum Demand { Morning, Evening, Balanced }
    internal enum Step { Setup, Open, Drain, Transfer, Check, Complete, Reset, Halt }

    internal sealed class Metrics {
        internal int Split,Arrived,Passed,WaitingIn,WaitingOut,Driving,Done;
        internal long Total,EntryWait,OnRoad;
        internal int Waiting {get{return WaitingIn+WaitingOut;}}
        internal double Mean {get{return Done==0?0:(double)Total/Done;}}
        internal double WaitMean {get{return Done==0?0:(double)EntryWait/Done;}}
        internal double RoadMean {get{return Done==0?0:(double)OnRoad/Done;}}
        internal int PeakQueue,Borrowed,Original,Restored;
        internal int InTrips,OutTrips;
        internal long InFrames,OutFrames;
        internal double InMean { get{return InTrips==0?0:InFrames/(double)InTrips;} }
        internal double OutMean { get{return OutTrips==0?0:OutFrames/(double)OutTrips;} }
    }

    // Constructed on the simulation thread, then published as one immutable sample.
    internal sealed class Snapshot {
        internal int Round,Time,Split=2,Next=2,Strip=-1,Occupants,Count,Switches;
        internal int RecentIn,RecentOut,Closed=-1,Empty=-1,LastOpen=-1;
        internal int SpeedHint=3;
        internal bool Truck,EntryRule;
        internal int DriveFrame,West,East,WestIn,WestOut,EastIn,EastOut,FirstTravel,LastTravel;
        internal float WestPressure,EastPressure,MinClearance;
        internal bool Seen;
        internal bool Interlocked,NoScan;
        internal Demand Profile;
        internal float Motion;
        internal Step Phase;
        internal Metrics Fixed,Tidal;
        internal int[] FixedPeaks,TidalPeaks;
        internal string Issue;
    }
}
