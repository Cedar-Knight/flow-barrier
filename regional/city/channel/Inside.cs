using System;
using System.Collections.Generic;
using System.IO;
using ColossalFramework;
using TrafficManager.API.Traffic.Enums;
using TrafficManager.Manager.Impl;
using TrafficManager.Manager.Impl.LaneConnection;

namespace TidalCity {
    // Only the three branch-free intermediate joints. Keep both ordinary
    // receiving choices, connect the loan to itself, and preserve the sole
    // ordinary donor lane. Do not assign or move individual vehicles.
    internal sealed class Inside : IDisposable {
        private struct Edge {
            internal ushort node;
            internal uint from,to;
            internal bool start;
        }
        private readonly List<Edge> plan=new List<Edge>(),owned=new List<Edge>();
        private readonly StreamWriter log;
        private readonly Street street;
        private int latest;
        private readonly bool atStart;
        private bool disposed;
        private readonly LaneConnectionManager manager=LaneConnectionManager.Instance;
        private readonly JunctionRestrictionsManager rules=JunctionRestrictionsManager.Instance;
        private readonly bool[] uturn=new bool[6];
        private static uint Slot(Street.Link s,int k){
            var net=Singleton<NetManager>.instance;
            uint lane=s.all[k];
            if(s.invert||s.towardsEnd!=(s.slot==6)||(s.slot!=6&&s.slot!=7)||lane==0||net.m_lanes.m_buffer[lane].m_segment!=s.id||
                  !Street.Car(s.palette[Street.Borrowed].m_lanes[k]))
                throw new Exception("Unknown inside lane");
            return lane;
        }
        private void Link(ushort node,Street.Link a,int slot,Street.Link b,int next,bool start){
            plan.Add(new Edge{node=node,from=Slot(a,slot),to=Slot(b,next),start=start});
        }
        internal Inside(Street s){
            street=s;
            bool west=File.Exists(Host.FileAt("reverse.txt"));
            atStart=!west;
            if(s.links.Length!=4||s.nodes[1]!=(west?10595:9519)||s.nodes[2]!=7715||s.nodes[3]!=(west?9519:10595)||
                !File.Exists(Host.FileAt(west?"west-inlet.txt":"turn-limit.txt"))||!File.Exists(Host.FileAt("channel.txt")))
                throw new InvalidOperationException("Channel scope");
            var net=Singleton<NetManager>.instance;
            for(int i=0;i<3;i++){
                ushort node=s.nodes[i+1];
                var left=s.links[i];var right=s.links[i+1];
                var a=net.m_segments.m_buffer[left.id];var b=net.m_segments.m_buffer[right.id];
                if((atStart?a.m_startNode:a.m_endNode)!=node||
                    (atStart?b.m_endNode:b.m_startNode)!=node||
                    manager.HasNodeConnections(node))throw new Exception("Channel node occupied");
                uturn[2*i]=rules.IsUturnAllowed(left.id,atStart);
                uturn[2*i+1]=rules.IsUturnAllowed(right.id,!atStart);
                int loan=west?6:7;
                int donor=west?4:5;
                if(left.slot!=loan||right.slot!=loan)throw new Exception("Channel lane");
                Link(node,left,loan,right,loan,atStart);
                Link(node,right,donor,left,donor,!atStart);
                int[] ordinary=west?new[]{5,7}:new[]{4,6};
                foreach(int from in ordinary)foreach(int to in ordinary)
                    Link(node,left,from,right,to,atStart);
            }
            log=new StreamWriter(Host.FileAt("channel.csv"));
            log.WriteLine("tick,event,owned,connections,mismatched,uturn_changed");
            Verify(0,"BASE",false);
        }
        private bool Connected(Edge e){
            return manager.AreLanesConnected(e.from,e.to,e.start,LaneEndTransitionGroup.Road);
        }
        private void Verify(int t,string ev,bool on){
            latest=t;
            int count=0,bad=0,changed=0;
            for(int i=0;i<3;i++){
                if(rules.IsUturnAllowed(street.links[i].id,atStart)!=uturn[2*i])changed++;
                if(rules.IsUturnAllowed(street.links[i+1].id,!atStart)!=uturn[2*i+1])changed++;
                if(manager.HasNodeConnections(street.nodes[i+1])!=on)bad++;
            }
            foreach(var e in plan){
                if(manager.HasConnections(e.from,e.start)!=on)bad++;
                if(on&&Connected(e))count++;
            }
            log.WriteLine(t+","+ev+","+owned.Count+","+count+","+bad+","+changed);
            if(ev!="SAMPLE")log.Flush();
            if(changed!=0||bad!=0||count!=(on?18:0)||owned.Count!=count)
                throw new Exception("Channel connector readback failed at "+ev);
        }
        internal void Install(int tick){
            if(disposed||owned.Count!=0)throw new Exception("Channel re-entry");
            street.Verify(Street.Borrowed);
            Singleton<PathManager>.instance.WaitForAllPaths();
            for(int j=1;j<=3;j++)if(manager.HasNodeConnections(street.nodes[j]))
                throw new Exception("Channel acquired an outside connection");
            foreach(var e in plan){
                if(!manager.AddLaneConnection(e.from,e.to,e.start,LaneEndTransitionGroup.Road))
                    throw new Exception("No connector "+e.node+" "+e.from+"->"+e.to);
                owned.Add(e);
            }
            Verify(tick,"ON",true);
        }
        internal void Sample(int t){Verify(t,"SAMPLE",true);}
        internal void Remove(int tick,string reason){
            Singleton<PathManager>.instance.WaitForAllPaths();
            for(int i=owned.Count-1;i>=0;i--){
                var e=owned[i];
                if(!manager.RemoveLaneConnection(e.from,e.to,e.start,LaneEndTransitionGroup.Road))
                    throw new Exception("Cannot release inside connector");
                owned.RemoveAt(i);
            }
            Verify(tick,reason,false);
        }
        public void Dispose(){
            if(disposed)return;
            disposed=true;
            try{if(owned.Count>0)Remove(latest,"CLEANUP");}
            finally{log.Dispose();}
        }
    }
}
