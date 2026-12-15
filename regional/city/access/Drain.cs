using System;
using System.IO;
using ColossalFramework;

namespace TidalCity {
    internal sealed partial class Export {
        // The ordinary route audit tests the positive case when traffic opens.
        // At the return request, try the same endpoints again, followed by a
        // neighbouring through lane. Release both synthetic route units at once.
        private byte NextOpen(Street.Link e){
            var lanes=e.palette[Street.Borrowed].m_lanes;
            for(byte k=0;k<lanes.Length;k++)
                if(k!=e.slot&&Street.Car(lanes[k])&&Street.Forward(lanes[k],e.invert)==e.towardsEnd)return k;
            throw new Exception("No parallel through lane");
        }
        private void ProbeGate(bool selected){
            var a=street.links[0];var b=street.links[street.links.Length-1];
            var begin=new PathUnit.Position{m_segment=a.id,m_lane=selected?a.slot:NextOpen(a),m_offset=(byte)(a.towardsEnd?36:219)};
            var end=new PathUnit.Position{m_segment=b.id,m_lane=selected?b.slot:NextOpen(b),m_offset=(byte)(b.towardsEnd?219:36)};
            var pm=Singleton<PathManager>.instance;
            var rand=new ColossalFramework.Math.Randomizer((uint)(tick+5));
            uint path;
            if(!pm.CreatePath(out path,ref rand,Singleton<SimulationManager>.instance.m_currentBuildIndex,begin,end,
                NetInfo.LaneType.Vehicle,VehicleInfo.VehicleType.Car,VehicleInfo.VehicleCategory.PassengerCar,5000f))
                throw new Exception("Could not queue admission check");
            try{
                pm.WaitForAllPaths();
                var pool=pm.m_pathUnits.m_buffer;
                bool ok=(pool[path].m_pathFindFlags&PathUnit.FLAG_READY)!=0;
                bool failed=(pool[path].m_pathFindFlags&PathUnit.FLAG_FAILED)!=0;
                using(var f=new StreamWriter(Host.FileAt("admission.csv"),true)){
                    if(selected)f.WriteLine("tick,selected,start,first,end,last,ready,failed,denials,segment,slot");
                    string head=tick+","+(selected?1:0)+","+a.id+","+begin.m_lane+","+b.id+","+end.m_lane+","+
                        (ok?1:0)+","+(failed?1:0)+","+Admission.Denials+",";
                    if(!ok)f.WriteLine(head+"0,0");
                    int depth=0;
                    for(uint p=path;ok&&p>0;p=pool[p].m_nextPathUnit){
                        if(++depth>48)throw new Exception("Oversize admission probe");
                        for(int k=0;k<pool[p].m_positionCount;k++){
                            var q=pool[p].GetPosition(k);
                            f.WriteLine(head+q.m_segment+","+q.m_lane);
                        }
                    }
                }
                Host.Log("Admission probe selected="+selected+" ready="+ok+" failed="+failed+" rejected="+Admission.Denials);
            }finally{pm.ReleasePath(path);}
        }
        private void CheckDrain(Reading r,bool begin){
            if(!Admission.Enabled)return;
            if(begin){
                Admission.Start(street);
                ProbeGate(true);
                ProbeGate(false);
            }
            if(!Admission.Holding)throw new Exception("Admission check missing");
            using(var f=new StreamWriter(Host.FileAt("drain.csv"),true)){
                if(begin)f.WriteLine("tick,state,denials,units,unit,index,segment,slot,offset");
                var pool=Singleton<PathManager>.instance.m_pathUnits.m_buffer;
                string prefix=tick+","+state+","+Admission.Denials+","+r.matches+",";
                if(r.matches==0)f.WriteLine(prefix+"0,0,0,0,0");
                foreach(var item in interesting){
                    var p=pool[item.Key].GetPosition(item.Value);
                    if(!InLane(p))throw new Exception("Booked position lost during probe");
                    f.WriteLine(prefix+item.Key+","+item.Value+","+p.m_segment+","+p.m_lane+","+p.m_offset);
                }
            }
        }
    }
}
