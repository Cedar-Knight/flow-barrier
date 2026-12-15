// Site 3 has a straight plan alignment. Re-survey the actual chain on every
// load. Do not place the articulated divider on arbitrary roads or on curves.
using System;
using UnityEngine;
using TidalBarrier;

namespace TidalCity {
    internal sealed class Alignment {
        // The stop in 3+1 remains 1.50 m beyond the loan centre in both profiles.
        internal const float Radius=.120f,Setback=(float)Articulation.Shift-1.50f;
        internal const float MidTravel=.5f*(float)Articulation.Shift;
        internal readonly Vector3 middle;
        internal readonly float sign;
        private readonly Vector3[] stations=new Vector3[65];
        internal Alignment(Street street){
            ushort[] ids={35778,5620,35006,2739};
            if(street.links.Length!=ids.Length)throw new Exception("Strip changed");
            bool west=street.links[0].slot==6;
            if(west!=System.IO.File.Exists(Host.FileAt("reverse.txt")))throw new Exception("Rail direction");
            if(west)Array.Reverse(ids);
            sign=west?-1f:1f;
            int next=0;
            for(int i=0;i<ids.Length;i++){
                var e=street.links[i];
                if(e.id!=ids[i]||e.slot!=(west?6:7)||e.towardsEnd!=west||e.witness.Length!=17)throw new Exception("Lane changed");
                for(int j=0;j<=16;j++){
                    var p=e.witness[west?j:16-j];
                    if(j==0&&i>0){
                        if(!((stations[next-1]-p).sqrMagnitude<.0001f))throw new Exception("Broken strip");
                        continue;
                    }
                    if(!(Mathf.Abs(p.z+320.3123f-4.5f*sign)<.001f&&Mathf.Abs(p.y-286)<2))throw new Exception("Unsurveyed cross section");
                    if(next>0){
                        var q=stations[next-1];
                        if(!(sign*(p.x-q.x)>0&&Mathf.Abs((p.y-q.y)/(p.x-q.x))<.02f))throw new Exception("Slope or order");
                    }
                    stations[next++]=p;
                }
            }
            if(next!=65||Mathf.Abs(sign*(stations[64].x-stations[0].x)-328f)>.02f)throw new Exception("Length changed");
            var c=(stations[64]+stations[0])*.5f;
            middle=new Vector3(c.x,Level(c.x),c.z-sign*Setback);
        }
        internal float Level(float x){
            int low=0,high=64;
            while(high-low>1){int m=(low+high)/2;if(sign*(stations[m].x-x)>0)high=m;else low=m;}
            var a=stations[low];var b=stations[high];
            return Mathf.Lerp(a.y,b.y,(x-a.x)/(b.x-a.x));
        }
        internal Vector3 Pin(int f,int j){
            var table=Articulation.Table;
            float x=middle.x+sign*(float)table.X[f,j];
            return new Vector3(x,Level(x),middle.z+sign*(float)table.Z[f,j]);
        }
        // Bound the full span of all pins that could intersect the projected
        // vehicle box, including both adjoining links. Preserve the worst case.
        internal float Separation(int step,float x,float z,float dx,float dz){
#if CITY_BOW
            if(step==Articulation.Steps)
#else
            if(step==0||step==Articulation.Steps)
#endif
                return Mathf.Abs(z-(step==0?0:(float)Articulation.Shift))-dz-Radius;
            var tab=Articulation.Table;
            float lo=float.MaxValue,hi=float.MinValue;
            for(int j=0;j<Articulation.Count;j++){
                if(tab.X[step,j]>x+dx+Radius)break;
                if(tab.X[step,j+1]<x-dx-Radius)continue;
                float a=(float)tab.Z[step,j],b=(float)tab.Z[step,j+1];
                lo=Math.Min(lo,Math.Min(a,b));hi=Math.Max(hi,Math.Max(a,b));
            }
            // A curved end shortens the projected span slightly. Keep the
            // adjacent terminal pin in the bound even beyond the final joint.
            if(lo>hi)lo=hi=(float)tab.Z[step,x<0?0:Articulation.Count];
            return Mathf.Max(lo-z,z-hi)-dz-Radius;
        }
    }
}
