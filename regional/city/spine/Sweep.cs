// The topological lane lock remains the primary veto. Include the entire
// translating strip and the two terminal rollers in the test for each step.
using System;
using System.IO;
using UnityEngine;
using TidalBarrier;

namespace TidalCity {
    internal sealed partial class Export {
        private Alignment railMap;
        private StreamWriter railLog,exposure,nearDivider;
        private int railStep,checkedBoxes,sweepLive,sweepParked,contacts;
        private int RailTarget {get{return returning?0:Articulation.Steps;}}
        private bool RailLatched(string action){
            if(action=="WITHDRAW"||action=="RESTORED")return railStep==0;
            if(action=="RETURN_WITHDRAW"||action=="OPEN")return railStep==Articulation.Steps;
            return action=="INVERT_CLOSED"&&railStep==RailTarget;
        }
        private void BeginRail(){
            railMap=new Alignment(street);
#if CITY_BOW
            InspectLamps();
#endif
            railLog=Open("rail");
            railLog.WriteLine("tick,state,returning,armed,entered,before,after,due,scan,units,signal,physical,parked,current,reservations,unknown,pending,swept_live,swept_parked,boxes,contacts");
            // Diagnostic witnesses only. This stream never grants clearance.
            nearDivider=Open("near-divider");
            nearDivider.WriteLine("tick,id,identity,model,flags,source,target,path,index,parking,arriving,waiting,step,gap,x,z,to_x,to_z,last_x,last_z");
            exposure=Open("envelope");
            exposure.WriteLine("tick,id,step,x,z,dx,dz,gap");
            var k=Articulation.Table;
            using(var knots=Open("pins")){
                knots.WriteLine("step,joint,x,y,z");
                for(int s=0;s<=Articulation.Steps;s++){
                    k.Confirm(s);
                    for(int i=0;i<=Articulation.Count;i++){
                        var p=railMap.Pin(s,i);
                        knots.WriteLine(s+","+i+","+p.x.ToString("R",Inv)+","+p.y.ToString("R",Inv)+","+p.z.ToString("R",Inv));
                    }
                }
            }
#if CITY_FILM
            RailFrames.Begin(duration);
#endif
        }
        private bool BeforeRail(){
            checkedBoxes=sweepLive=sweepParked=contacts=0;
            return first&&state==(returning?Street.Reserved:Street.Withdrawn)&&
                tick-entered>416&&railStep!=RailTarget;
        }
        private bool InRegion(Vector3 position){
            var p=position-railMap.middle;
            return Mathf.Abs(p.x)<=240&&Mathf.Abs(p.y)<=100&&Mathf.Abs(p.z)<=100;
        }
        private bool RailOverlap(int id,Vector3 position,Quaternion rot,Vector3 size,ref Reading r){
            float norm=Quaternion.Dot(rot,rot);
            if(!(norm>.998f&&norm<1.002f&&size.x>0&&size.z>0&&size.y>0)){
                r.invalid++;return true;
            }
            // Include pitch, bank and height in the projection. The broad phase
            // covers an extra 96 m on each side of this stock city street.
            var right=(rot*Vector3.right)*(.5f*size.x);
            var fwd=(rot*Vector3.forward)*(.5f*size.z);
            var up=(rot*Vector3.up)*size.y;
            var c=position-railMap.middle;
            // Local X follows the new traffic direction. Rotate both axes
            // together on the westbound configuration, maintaining handedness.
            c.x*=railMap.sign;c.z*=railMap.sign;
            float dx=Mathf.Abs(right.x)+Mathf.Abs(fwd.x)+Mathf.Abs(up.x);
            float dz=Mathf.Abs(right.z)+Mathf.Abs(fwd.z)+Mathf.Abs(up.z);
            float dy=Mathf.Abs(right.y)+Mathf.Abs(fwd.y)+Mathf.Abs(up.y);
            if(Mathf.Abs(c.x)>136+Alignment.Radius+dx||Mathf.Abs(c.y)>4+dy||
               Mathf.Abs(c.z-Alignment.MidTravel)>Alignment.MidTravel+4+dz)return false;
            checkedBoxes++;
            float gap=railMap.Separation(railStep,c.x,c.z,dx,dz);
            if(gap<=0)contacts++;
            if(id>0&&(gap<=0||(gap<.5f&&tick%8==0))){
                var v=ColossalFramework.Singleton<VehicleManager>.instance.m_vehicles.m_buffer[id];
                var a=v.GetTargetPos(0);
                var b=v.GetTargetPos(3);
                nearDivider.WriteLine(tick+","+id+","+generation[id]+","+v.m_infoIndex+","+(uint)v.m_flags+","+
                    v.m_sourceBuilding+","+v.m_targetBuilding+","+v.m_path+","+v.m_pathPositionIndex+","+
                    (((v.m_flags&Vehicle.Flags.Parking)!=0)?1:0)+","+(((v.m_flags&Vehicle.Flags.Arriving)!=0)?1:0)+","+
                    (((v.m_flags&Vehicle.Flags.WaitingPath)!=0)?1:0)+","+railStep+","+gap.ToString("R",Inv)+","+
                    F(position.x)+","+F(position.z)+","+F(a.x)+","+F(a.z)+","+F(b.x)+","+F(b.z));
            }
            exposure.WriteLine(tick+","+id+","+railStep+","+c.x.ToString("R",Inv)+","+c.z.ToString("R",Inv)+","+
                dx.ToString("R",Inv)+","+dz.ToString("R",Inv)+","+gap.ToString("R",Inv));
            if(c.z+dz < -Alignment.Radius||c.z-dz>Articulation.Shift+Alignment.Radius)return false;
            if(id>0)sweepLive++;
            else sweepParked++;
            return true;
        }
        private void AdvanceRail(bool due,bool scan,bool signal,Reading r){
            int before=railStep;
            if(due&&signal&&r.Empty&&r.allocation>0&&sweepLive==0&&sweepParked==0&&contacts==0){
                railStep+=returning?-1:1;
                Articulation.Table.Confirm(railStep);
            }
            railLog.WriteLine(tick+","+state+","+(returning?1:0)+","+(first?1:0)+","+entered+","+before+","+railStep+","+
                (due?1:0)+","+(scan||due?1:0)+","+r.allocation+","+(signal?1:0)+","+r.live+","+r.parked+","+r.onPath+","+
                r.matches+","+r.invalid+","+r.pending+","+sweepLive+","+sweepParked+","+checkedBoxes+","+contacts);
            if(tick%512==0){railLog.Flush();exposure.Flush();nearDivider.Flush();}
#if CITY_FILM
            RailFrames.Record(tick,railStep);
#endif
        }
    }

#if CITY_FILM
    internal static class RailFrames {
        private static int[] steps;
        private static volatile int written;
        internal static void Begin(int end){steps=new int[end+1];written=0;}
        internal static void Record(int t,int pose){steps[t]=pose;written=t;}
        internal static float Pose(double reference,out int newest){
            newest=written;
            if(reference<=0||newest==0)return 0;
            int lo=Math.Min((int)reference,newest);
            int hi=Math.Min(lo+1,newest);
            return Mathf.Lerp(steps[lo],steps[hi],(float)(reference-lo));
        }
    }
#endif
}
