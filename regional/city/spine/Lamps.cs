#if CITY_BOW
// The dry stock test has a fixed surveyed fixture list. Refuse to move if
// any sampled pose intersects an enlarged base disc, even before traffic.
using System;
using System.IO;
using UnityEngine;
using TidalBarrier;

namespace TidalCity {
    internal sealed partial class Export {
        private void InspectLamps(){
            string[] input=File.ReadAllLines(Host.FileAt("lamp-gate.csv"));
            if(input.Length!=9||input[0]!="segment,x,y,z,radius_m")throw new Exception("No lamp survey");
            int[] sections={35778,5620,35006,2739};
            double last=double.MinValue;
            using(var log=Open("lamp-check")){
                log.WriteLine("segment,x,z,gap_m,step,joint");
                for(int i=1;i<input.Length;i++){
                    var fields=input[i].Split(',');
                    if(fields.Length!=5||int.Parse(fields[0],Inv)!=sections[(i-1)/2])throw new Exception("Missing lamp");
                    double x=double.Parse(fields[1],Inv),y=double.Parse(fields[2],Inv),z=double.Parse(fields[3],Inv);
                    double radius=double.Parse(fields[4],Inv);
                    double level=railMap.Level((float)x);
                    if(!(x>last&&Math.Abs(y-level)<.6&&Math.Abs(z-railMap.middle.z)<.001&&radius==.30))
                        throw new Exception("Unknown lamp base or order");
                    last=x;
                    int f=-1,k=-1;
                    double best=double.MaxValue;
                    for(int s=0;s<=Articulation.Steps;s++){
                        var a=railMap.Pin(s,0);
                        for(int j=0;j<Articulation.Count;j++){
                            var b=railMap.Pin(s,j+1);
                            double dx=(double)b.x-a.x,dz=(double)b.z-a.z;
                            double u=Math.Min(1,Math.Max(0,((x-a.x)*dx+(z-a.z)*dz)/(dx*dx+dz*dz)));
                            double rx=x-a.x-dx*u,rz=z-a.z-dz*u;
                            double gap=Math.Sqrt(rx*rx+rz*rz)-radius-Alignment.Radius;
                            if(!(gap>.05))throw new Exception("Insufficient lamp gap");
                            if(gap<best){best=gap;f=s;k=j;}
                            a=b;
                        }
                    }
                    log.WriteLine(fields[0]+","+fields[1]+","+fields[3]+","+best.ToString("R",Inv)+","+f+","+k);
                }
            }
            Host.Log("Surveyed lamp screen passed 8 x 417 poses");
        }
    }
}
#endif
