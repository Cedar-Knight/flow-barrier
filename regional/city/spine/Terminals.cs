#if CITY_END_GUARD
using System;
using System.IO;

namespace TidalCity {
    internal sealed partial class Export {
        private StreamWriter intent,terminalLog;
        private void OpenTerminals(){
            if(File.ReadAllText(Host.FileAt("end-guard.txt")).Trim()!="terminal-v1")
                throw new Exception("Missing terminal screen profile");
            foreach(var l in street.links)
                if(l.slot!=7||l.all[5]==0)throw new Exception("Unsuitable frontage");
            intent=Open("curb-screen");
            intent.WriteLine("tick,state,returning,step,units,path_pending,screen,terminals,blocked");
            terminalLog=Open("curb-ends");
            terminalLog.WriteLine("tick,unit,index,count,next,segment,slot,offset");
        }
        // Preliminary clearance only. A terminal in the neighbouring lane
        // may discharge a vehicle into the travel envelope after path release.
        // Do not identify, reroute or cancel its owner.
        private bool ScreenTerminals(){
            return state==(returning?Street.Reserved:Street.Withdrawn)&&railStep!=RailTarget;
        }
        private bool IsTerminal(PathUnit.Position p){
            if(p.m_lane!=5)return false;
            foreach(var l in street.links)if(l.id==p.m_segment)return true;
            return false;
        }
        private void RememberTerminals(bool active,int n,ref Reading r){
            intent.WriteLine(tick+","+state+","+(returning?1:0)+","+railStep+","+r.allocation+","+
                r.pending+","+(active?1:0)+","+n+","+(n>0?1:0));
            // Use the existing veto and require the full re-arm delay on both legs.
            r.pending+=n;
            if(tick%512==0){intent.Flush();terminalLog.Flush();}
        }
    }
}
#endif
