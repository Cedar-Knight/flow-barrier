// Synchronized fixed phases on generated junctions only. No shared road template is changed.
using System;
using System.IO;
using ColossalFramework;
using State = RoadBaseAI.TrafficLightState;

namespace TidalStudy {
    public sealed partial class Bench {
        private bool SignalTest { get { return batch >= 300; } }
        private int DemandEnd { get { return SignalTest ? Horizon : ReleaseEnd; } }

        private sealed partial class Journey {
            public int crossing=-1, held, red, firstHold=-1, lastHold=-1;
        }

        private sealed partial class Merge {
            public ushort[] endNode = new ushort[4];
            public ushort[] approach = new ushort[4];
            public int nMain, nSide, verified, priorChanged, lostFlag;
        }

        private static bool Green(bool side,int t) {
            int p=t%256;
            return side ? p>=152 && p<248 : p<144;
        }

        private static void FindLights(Merge m) {
            var segments = Singleton<NetManager>.instance.m_segments.m_buffer;
            for(int k=0;k<4;k++) {
                ushort id = k==2 ? m.feeder : m.test.routes[k==3 ? 5 : k].segments[3];
                m.approach[k]=id;
                m.endNode[k]=segments[id].m_endNode;
            }
            if(m.endNode[0]==m.endNode[1] || m.endNode[0]!=m.endNode[3] || m.endNode[1]!=m.endNode[2])
                throw new Exception("Expected two independent junctions");
        }

        private static State ReadLight(ushort node,ref NetSegment segment,uint frame) {
            State car,ped;
            RoadBaseAI.GetTrafficLightState(node,ref segment,frame,out car,out ped);
            return car;
        }

        private static void SetLights(Merge m,int t) {
            var net=Singleton<NetManager>.instance;
            var segments=net.m_segments.m_buffer;
            var nodes=net.m_nodes.m_buffer;
            if(Green(false,t)) m.nMain++;
            if(Green(true,t)) m.nSide++;
            for(int k=0;k<4;k++) {
                ushort junction=m.endNode[k],link=m.approach[k];
                if(segments[link].m_endNode!=junction ||
                    (nodes[junction].m_flags & NetNode.Flags.Junction)==0 ||
                    (segments[link].m_flags & NetSegment.Flags.Created)==0)
                    throw new Exception("Signal link changed "+m.test.Key+" "+k);
                if(t>0) {
                    State old=Green(k==3,t-1) ? State.Green : State.Red;
                    if((nodes[junction].m_flags & NetNode.Flags.TrafficLights)==0) m.lostFlag++;
                    if(ReadLight(junction,ref segments[link],0u)!=old ||
                       ReadLight(junction,ref segments[link],256u)!=old) m.priorChanged++;
                }
                nodes[junction].m_flags|=NetNode.Flags.TrafficLights|NetNode.Flags.CustomTrafficLights;
                State expected=Green(k==3,t) ? State.Green : State.Red;
                // Both native phase buffers must agree, regardless of node simulation group.
                for(uint f=0;f<=256;f+=256) {
                    RoadBaseAI.SetTrafficLightState(junction,ref segments[link],f,expected,State.Red,true,false);
                    if(ReadLight(junction,ref segments[link],f)!=expected)
                        throw new Exception("Signal readback "+m.test.Key+" "+k+" "+t);
                    m.verified++;
                }
            }
        }

        private static void NoteSignal(Journey tr,int t,float progress,float speedSquared) {
            if(tr.crossing<0 && progress>=242f) tr.crossing=t;
            if(tr.crossing<0 && progress>=20f && speedSquared<0.01f) {
                if(tr.held==0) tr.firstHold=t;
                tr.lastHold=t;
                tr.held++;
                if(!Green(tr.d==2,t-1)) tr.red++;
            }
        }

        private static string SignalFields(Journey tr) {
            return ","+tr.crossing+","+tr.held+","+tr.red+","+tr.firstHold+","+tr.lastHold;
        }

        private void SaveSignals() {
            using(var log=new StreamWriter(Path.Combine(Driver.Folder,"signals.csv"))) {
                log.WriteLine("seed,scene,rule,junction1,junction2,link0,link1,link2,linkC,main_green,side_green,readbacks,prior_changed,lost_flag");
                foreach(var m in networks) {
                    log.WriteLine(m.test.Key+","+m.endNode[0]+","+m.endNode[1]+","+
                         m.approach[0]+","+m.approach[1]+","+m.approach[2]+","+m.approach[3]+","+
                         m.nMain+","+m.nSide+","+m.verified+","+m.priorChanged+","+m.lostFlag);
                }
            }
        }
    }
}
