// Exploratory junction treatment for the 17368 -> 24701 direction only.
// Keep the signal plan and original side-road turns. Prevent new paths from
// the short turning arm into the borrowed lane. No vehicle is reassigned.
using System;
using System.Collections.Generic;
using System.IO;
using ColossalFramework;
using TrafficManager.API.Traffic.Enums;
using TrafficManager.Manager.Impl;
using TrafficManager.Manager.Impl.LaneConnection;

namespace TidalCity {
    internal sealed class SideTurn : IDisposable {
        private const ushort Junction=17368,Side=16519,First=35778,Approach=16012;
        private const uint Source=45197,Loan=39395;
        private readonly uint[] original={95003,78764,90235,209497};
        private readonly List<uint> placed=new List<uint>();
        private readonly LaneConnectionManager manager=LaneConnectionManager.Instance;
        private readonly JunctionRestrictionsManager rules=JunctionRestrictionsManager.Instance;
        private readonly StreamWriter log;
        private readonly Street street;
        private readonly bool allowsUTurn;
        private bool engaged,disposed;
        private int last;
        internal SideTurn(Street s){
            if(Host.Mode!="Street"||s.links.Length!=4||s.nodes[0]!=Junction||s.nodes[4]!=24701||
               s.links[0].lane!=Loan||s.links[0].id!=First||File.Exists(Host.FileAt("shadow.txt"))||
               !File.Exists(Host.FileAt("drain.txt"))||!File.Exists(Host.FileAt("signals.txt")))
                throw new InvalidOperationException("Wrong intersection or direction for side turn");
            street=s;
            var net=Singleton<NetManager>.instance;
            if(net.m_segments.m_buffer[Side].m_startNode!=Junction||net.m_segments.m_buffer[First].m_endNode!=Junction||
               net.m_segments.m_buffer[Approach].m_startNode!=Junction||manager.HasNodeConnections(Junction))
                throw new InvalidOperationException("Existing connectors or different orientation");
            VerifySlot(Side,4,Source);VerifySlot(First,7,Loan);
            VerifySlot(Approach,5,original[0]);VerifySlot(Approach,7,original[1]);
            VerifySlot(First,4,original[2]);VerifySlot(First,6,original[3]);
            // Explicit lane connectors can suppress relaxed U-turns as well.
            // Never create a U-turn or change the player's junction settings.
            allowsUTurn=rules.IsUturnAllowed(Side,true);
            log=new StreamWriter(Host.FileAt("side-turn.csv"),false);
            log.WriteLine("tick,event,node,source,borrow,owned,targets,into_loan,connected,uturn_rule");
            Record(0,"BASE");
        }
        private static void VerifySlot(ushort segment,int slot,uint lane){
            var net=Singleton<NetManager>.instance;
            uint id=net.m_segments.m_buffer[segment].m_lanes;
            for(int i=0;i<slot&&id!=0;i++)id=net.m_lanes.m_buffer[id].m_nextLane;
            if(id!=lane||net.m_lanes.m_buffer[lane].m_segment!=segment)
                throw new InvalidOperationException("Unknown turn lane "+lane);
        }
        private void Record(int t,string ev){
            last=t;
            bool link=manager.HasConnections(Source,true);
            bool entry=manager.AreLanesConnected(Source,Loan,true,LaneEndTransitionGroup.Road);
            int allowed=0;
            foreach(uint target in original)
                if(manager.AreLanesConnected(Source,target,true,LaneEndTransitionGroup.Road))allowed++;
            bool u=rules.IsUturnAllowed(Side,true);
            log.WriteLine(t+","+ev+","+Junction+","+Source+","+Loan+","+placed.Count+","+allowed+","+
                (entry?1:0)+","+(link?1:0)+","+(u?1:0));
            if(ev!="SAMPLE")log.Flush();
            if(engaged!=link||u!=allowsUTurn||(engaged&&(entry||allowed!=4||placed.Count!=4)))
                throw new InvalidOperationException("Unexpected TMPE turn readback");
        }
        internal void Install(int tick){
            if(disposed||engaged||placed.Count!=0||manager.HasNodeConnections(Junction))
                throw new InvalidOperationException("Side turn already occupied");
            Singleton<PathManager>.instance.WaitForAllPaths();
            street.Verify(Street.Reserved);
            foreach(uint target in original){
                if(!manager.AddLaneConnection(Source,target,true,LaneEndTransitionGroup.Road))
                    throw new InvalidOperationException("Could not add connector "+target);
                placed.Add(target);
            }
            engaged=true;
            Record(tick,"ON");
        }
        internal void Inspect(int tick){
            if(!engaged||disposed)throw new InvalidOperationException("Missing loan turn treatment");
            Record(tick,"SAMPLE");
        }
        private void RemoveOwn(){
            Singleton<PathManager>.instance.WaitForAllPaths();
            for(int j=placed.Count-1;j>=0;j--){
                if(!manager.RemoveLaneConnection(Source,placed[j],true,LaneEndTransitionGroup.Road))
                    throw new InvalidOperationException("Could not release connector "+placed[j]);
                placed.RemoveAt(j);
            }
            engaged=false;
            if(manager.HasNodeConnections(Junction))throw new InvalidOperationException("Junction still linked");
        }
        internal void Withdraw(int tick){
            if(!engaged||disposed)throw new InvalidOperationException("Unexpected turn release");
            street.Verify(Street.Reserved);
            RemoveOwn();
            Record(tick,"OFF");
        }
        public void Dispose(){
            if(disposed)return;
            disposed=true;
            try{
                if(placed.Count!=0){
                    RemoveOwn();
                    Record(last,"CLEANUP");
                }
            }finally{log.Dispose();}
        }
    }
}
