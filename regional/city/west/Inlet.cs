using System;
using System.IO;
using ColossalFramework;
using TrafficManager.API.Traffic.Enums;
using TrafficManager.Manager.Impl;
using TrafficManager.Manager.Impl.LaneConnection;

namespace TidalCity {
    // Retain one existing turn from the inner approach while it is open.
    // Ordinary outer-lane routing and all existing path records are untouched.
    internal sealed class Inlet : IDisposable {
        private const ushort Junction=24701,Entry=20472,First=2739;
        private const uint Source=43794,Outer=136221,Loan=65336;
        private readonly LaneConnectionManager manager=LaneConnectionManager.Instance;
        private readonly JunctionRestrictionsManager rules=JunctionRestrictionsManager.Instance;
        private readonly Street street;
        private readonly bool uturn;
        private readonly StreamWriter log;
        private bool owned,disposed,done;
        private int last;
        internal Inlet(Street s){
            if(Host.Mode!="Street"||s.links.Length!=4||s.nodes[0]!=Junction||s.nodes[4]!=17368||
               s.links[0].lane!=Loan||s.links[0].id!=First||s.links[0].slot!=6||
               File.Exists(Host.FileAt("shadow.txt"))||!File.Exists(Host.FileAt("reverse.txt"))||
               !File.Exists(Host.FileAt("drain.txt"))||!File.Exists(Host.FileAt("signals.txt"))||
               s.holdFor%32!=0)throw new InvalidOperationException("Wrong west inlet scope");
            street=s;
            var net=Singleton<NetManager>.instance;
            if(net.m_segments.m_buffer[Entry].m_endNode!=Junction||
               net.m_segments.m_buffer[First].m_startNode!=Junction||manager.HasNodeConnections(Junction))
                throw new InvalidOperationException("Occupied or unknown inlet");
            CheckSlot(Entry,3,Outer);CheckSlot(Entry,5,Source);CheckSlot(First,6,Loan);
            uturn=rules.IsUturnAllowed(Entry,false);
            log=new StreamWriter(Host.FileAt("west.csv"));
            log.WriteLine("tick,event,node,source,loan,owned,connected,inner,outer,uturn");
            Read(0,"BASE");
        }
        private static void CheckSlot(ushort id,int index,uint expected){
            var net=Singleton<NetManager>.instance;
            uint lane=net.m_segments.m_buffer[id].m_lanes;
            for(int k=0;k<index&&lane!=0;k++)lane=net.m_lanes.m_buffer[lane].m_nextLane;
            if(lane!=expected||net.m_lanes.m_buffer[lane].m_segment!=id)
                throw new Exception("Inlet lane mismatch");
        }
        private void Read(int t,string ev){
            last=t;
            bool edge=manager.AreLanesConnected(Source,Loan,false,LaneEndTransitionGroup.Road);
            bool inner=manager.HasConnections(Source,false),outer=manager.HasConnections(Outer,false);
            bool allowed=rules.IsUturnAllowed(Entry,false);
            log.WriteLine(t+","+ev+","+Junction+","+Source+","+Loan+","+(owned?1:0)+","+
                (edge?1:0)+","+(inner?1:0)+","+(outer?1:0)+","+(allowed?1:0));
            if(ev!="SAMPLE")log.Flush();
            if(outer||inner!=owned||owned!=manager.HasNodeConnections(Junction)||allowed!=uturn||(owned&&!edge))
                throw new Exception("Inlet connector readback "+ev);
        }
        internal void Install(int t){
            if(disposed||done||owned||manager.HasNodeConnections(Junction))
                throw new Exception("Inlet already owned");
            street.Verify(Street.Borrowed);
            Singleton<PathManager>.instance.WaitForAllPaths();
            if(!manager.AddLaneConnection(Source,Loan,false,LaneEndTransitionGroup.Road))
                throw new Exception("West inlet failed");
            owned=true;Read(t,"ON");
        }
        internal void Sample(int t){
            if(!owned&&!done)throw new Exception("Missing west inlet");
            Read(t,owned?"SAMPLE":"DRAIN");
        }
        internal void Release(int t,string ev){
            if(!owned||done)throw new Exception("Unexpected west inlet release");
            Singleton<PathManager>.instance.WaitForAllPaths();
            if(!manager.RemoveLaneConnection(Source,Loan,false,LaneEndTransitionGroup.Road))
                throw new Exception("West inlet not removed");
            owned=false;done=true;Read(t,ev);
        }
        public void Dispose(){
            if(disposed)return;
            disposed=true;
            try{if(owned)Release(last,"CLEANUP");}
            finally{log.Dispose();}
        }
    }
}
