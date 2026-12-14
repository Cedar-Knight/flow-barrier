using System;
using System.IO;
using System.Globalization;
using System.Threading;

namespace TidalBarrier {
    internal class Kinematics {
        internal static void Main(string[] a){
            Thread.CurrentThread.CurrentCulture=CultureInfo.InvariantCulture;
            var p=Articulation.Table;
            double maxAngle=0,maxSpeed=0,maxYaw=0,error=0,inset=0,rate=0;
            using(var data=new StreamWriter(a[0])){
                data.WriteLine("frame,joint,x,z,steer_rad,wheel_rad");
                for(int f=0;f<=Articulation.Steps;f++){
                    maxAngle=Math.Max(maxAngle,p.JointAngle[f]);
                    error=Math.Max(error,p.LengthError[f]);
                    maxSpeed=Math.Max(maxSpeed,p.PeakTravel[f]);
                    maxYaw=Math.Max(maxYaw,Math.Abs(p.Steer[f])*180/Math.PI);
                    if(f>0)rate=Math.Max(rate,Math.Abs(p.Steer[f]-p.Steer[f-1])*180/Math.PI);
                    inset=Math.Max(inset,68-p.X[f,Articulation.Count]);
                    for(int i=0;i<=Articulation.Count;i++)data.WriteLine(f+","+i+","+p.X[f,i].ToString("R")+","+p.Z[f,i].ToString("R")+","+p.Steer[f].ToString("R")+","+p.Roll[f].ToString("R"));
                }
            }
            Console.WriteLine("Bend {0:F4} degrees | speed {1:F5}/frame | joint error {2:E3} | inset {3:F5} | steer {4:F3} degrees | slew {5:F3} degrees/frame | roll {6:F3} rad",maxAngle,maxSpeed,error,inset,maxYaw,rate,p.Roll[Articulation.Steps]);
            double original=p.X[123,5];
            p.X[123,5]+=.01;
            bool rejected=false;
            try{p.Confirm(123);}catch(InvalidOperationException){rejected=true;}
            if(!rejected)throw new Exception("Changed joint not detected");
            p.X[123,5]=original;p.Confirm(123);
            p.Z[Articulation.Steps,4]=Double.NaN;
            try{p.Confirm(Articulation.Steps);}catch(InvalidOperationException){Console.WriteLine("Broken joint and nonfinite final alignment rejected.");return;}
            throw new Exception("Invalid position");
        }
    }
}
