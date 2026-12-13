// Independent, unsaved fixtures. Only generated roads carry test cars.
using System;
using System.Collections.Generic;
using System.IO;
using ColossalFramework;
using UnityEngine;

namespace TidalStudy {
    public sealed partial class Bench {
        private const int ReleaseEnd = 6400;
        private const int StopAt = 17344;
        private const int MergedFinish = 390, MergedExit = 405;
        private const int ReverseFinish = 135, ReverseExit = 150;
        private readonly List<Merge> networks = new List<Merge>();
        private int laneIdx;

        private sealed partial class Journey : Trip {
            public int approach = -1, downstream = -1, stopped;
            public int ahead = -1, actualLane = -1;
        }

        private sealed partial class Merge {
            public Test test = new Test();
            public List<Trip> side = new List<Trip>();
            public Queue<Trip> waitSide = new Queue<Trip>();
            public int releasedSide;
            public ushort[] exitSegment = new ushort[6];
            public ushort feeder;
            public List<Vector3> points = new List<Vector3>();
            public List<int> channels = new List<int>();
            public int like, unlike, upstream, downstream;
            public bool wide,mirror,steep;
            public int join=-1;
            public int branchClearance;
            public long pairs, shortPairs;
            public float minSquared = 1e8f;
            public int count { get { return test.calls.Count + side.Count; } }
        }

        private ushort Node(Vector3 location) {
            ushort id;
            if (!Singleton<NetManager>.instance.CreateNode(out id, ref random, road, location,
                    Singleton<SimulationManager>.instance.m_currentBuildIndex++))
                throw new Exception("Cannot allocate merge node");
            return id;
        }

        private ushort Link(ushort start, ushort end,NetInfo spec=null) {
            var nm = Singleton<NetManager>.instance;
            Vector3 dir = (nm.m_nodes.m_buffer[end].m_position - nm.m_nodes.m_buffer[start].m_position).normalized;
            uint build = Singleton<SimulationManager>.instance.m_currentBuildIndex++;
            ushort id;
            if (!nm.CreateSegment(out id,ref random,spec??road,start,end,dir,-dir,build,build,false))
                throw new Exception("Cannot allocate merge link");
            return id;
        }

        private PathUnit.Position Point(ushort id, int offset) {
            return new PathUnit.Position {m_segment=id, m_offset=(byte)offset, m_lane=(byte)laneIdx};
        }

        private void Roads(Merge m, int index) {
            // A0 and C enter B0. A1 and the inward loan A2 enter B1.
            // The usual outbound direction of A2 is channel 4. Channel 3 stays outbound.
            float z = -5000 + 208*index;
            int total=m.join<0 ? 2 : 3;
            var nodes = new ushort[total];
            var destinations = new PathUnit.Position[total];
            var mids = new ushort[total];
            var output=m.wide ? PrefabCollection<NetInfo>.FindLoaded("Highway") : road;
            if(output==null) throw new Exception("Missing exit road");
            for (int b=0;b<total;b++) {
                Vector3 pos = new Vector3(5156,220,z+32*b);
                nodes[b] = Node(pos);
                ushort prev = nodes[b], segment = 0;
                for (int k=1;k<=3;k++) {
                    ushort next = Node(pos+k*64*Vector3.right);
                    segment = Link(prev,next,output);
                    if (k==2) mids[b]=segment;
                    prev=next;
                }
                destinations[b] = Point(segment,220);
            }
            Route[] routes = m.test.routes;
            foreach (int j in new int[] {0,1,2,5}) {
                int b = j==0 || j==5 ? 0 : 1;
                if(m.join>=0) b=j==5 ? m.join : j;
                int line=j==5 ? (m.join==2 ? 3 : -1) : j;
                if(m.steep) line=j==5?-2:j==2?3:j;
                Vector3 origin = new Vector3(4900,220,z+32*line);
                var seg = new ushort[4];
                ushort p = Node(origin);
                for (int k=0;k<4;k++) {
                    ushort q = k==3 ? nodes[b] : Node(origin+(k+1)*64*Vector3.right);
                    seg[k] = Link(p,q);
                    p=q;
                }
                m.exitSegment[j]=mids[b];
                PathUnit.Position last=destinations[b];
                if(m.wide) {
                    float best=float.MinValue;
                    int side=j==0 || j==2 ? 1 : -1;
                    if(m.mirror) side=-side;
                    int lanes=0;
                    for(int l=0;l<output.m_lanes.Length;l++){
                        var lane=output.m_lanes[l];
                        if ((lane.m_vehicleType & VehicleInfo.VehicleType.Car)==0) continue;
                        lanes++;
                        if (lane.m_position*side>best) {
                            last.m_lane=(byte)l;
                            best=lane.m_position*side;
                        }
                    }
                    if(lanes!=3) throw new Exception("Unexpected exit width "+lanes);
                    if(index==0 && j==0) Driver.Log("Output "+output.name+" car lanes "+lanes);
                }
                routes[j] = new Route {segments=seg,a=Point(seg[0],60),b=last};
            }
            var reversible = routes[2].segments;
            // Leave the final connector pointing at B1. Reversing it changes a node
            // used by existing cars on A1, outside the strip that was drained.
            m.feeder=reversible[3];
            Array.Resize(ref reversible,3);
            routes[2].segments=reversible;
            routes[4] = new Route {segments=reversible, inverted=true,
                a=Point(reversible[2],195), b=Point(reversible[0],35)};
            var west = new ushort[3];
            var start = new Vector3(5092,220,z+(m.join==2 || m.steep ? 120:96));
            ushort prevNode = Node(start);
            for (int k=0;k<3;k++) {
                ushort next = Node(start+(k+1)*64*Vector3.left);
                west[k]=Link(prevNode,next);
                prevNode=next;
            }
            routes[3]=new Route {segments=west,a=Point(west[0],60),b=Point(west[2],220)};
        }

        private void BuildMerges() {
            if (batch < 200 || car.name!="Sedan") throw new Exception("Bad merge fixture");
            laneIdx=-1;
            for (int i=0;i<road.m_lanes.Length;i++)
                if ((road.m_lanes[i].m_vehicleType & VehicleInfo.VehicleType.Car)!=0) {
                    if (laneIdx!=-1) throw new Exception("Unexpected multiple car lanes");
                    laneIdx=i;
                }
            if (laneIdx<0) throw new Exception("Missing vehicle lane");
            Merge m = null;
            string[] lines = File.ReadAllLines(Path.Combine(Driver.Folder,"requests.csv"));
            bool diagnostic=batch==200 && lines.Length==9649;
            for (int i=1;i<lines.Length;i++) {
                var row=lines[i].Split(',');
                string key=row[0]+","+row[1]+","+row[2];
                if (m==null || m.test.Key!=key) {
                    m = new Merge();
                    var test=m.test;
                    test.seed=int.Parse(row[0]);
                    test.label=row[1];
                    test.rule=Array.IndexOf(Rules,row[2]);
                    test.am=3; test.pm=2; test.entryGap=6;
                    if(SignalTest) {
                        if(batch==300 ? test.seed!=781 : test.seed<801 || test.seed>820)
                            throw new Exception("Unexpected signal demand");
                        m.wide=true;
                        m.mirror=true;
                        test.current=test.target=test.Initial;
                    } else if(!diagnostic) {
                        if(batch==200 ? test.seed!=581 : test.seed<601 || test.seed>620)
                            throw new Exception("Unknown connected trial");
                        m.wide=true;
                        m.mirror=true;
                    } else if(test.seed==582) test.entryGap=12;
                    else if(test.seed==583) m.wide=true;
                    else if(test.seed==584) m.branchClearance=90;
                    else if(test.seed==585 || test.seed==586) {
                        m.wide=true; m.mirror=true; m.steep=test.seed==586;
                    } else if(test.seed==587 || test.seed==588) {
                        m.join=test.seed==587 ? 0 : 2; m.branchClearance=100;
                    }
                    if ((test.rule!=0 && test.rule!=1 && test.rule!=3 && !(SignalTest && test.rule==4)) || networks.Count>=48)
                        throw new Exception("Malformed merge input");
                    Roads(m,networks.Count);
                    networks.Add(m);
                }
                var tr=new Journey {idx=int.Parse(row[3]),d=int.Parse(row[4]),request=int.Parse(row[5])};
                if (tr.d<0 || tr.d>2 || tr.request<0 || tr.request>=DemandEnd || tr.idx!=m.count)
                    throw new Exception("Invalid demand");
                if (tr.d==2) m.side.Add(tr); else m.test.calls.Add(tr);
            }
            if (networks.Count==0) throw new Exception("No networks");
            foreach (var g in networks) {
                g.test.calls.Sort(Order);
                g.side.Sort(Order);
            }
            journeys=new StreamWriter(Path.Combine(Driver.Folder,"trips.csv"));
            journeys.WriteLine("seed,scene,rule,trip,direction,request,admit,spawn,approach,shared,finish,retire,channel,arm,exit,end_cm,slow,ahead_cm,exit_lane,destination_lane"+
                (SignalTest ? ",crossing,held,held_red,first_hold,last_hold" : ""));
            swaps=new StreamWriter(Path.Combine(Driver.Folder,"switches.csv"));
            swaps.WriteLine("seed,scene,rule,old_in,new_in,closed,empty,opened,from_channel,to_channel,segment1,segment2,segment3,feeder");
            decisions=new StreamWriter(Path.Combine(Driver.Folder,"decisions.csv"));
            decisions.WriteLine("seed,scene,rule,time,n_in,n_out,q_in,q_out,q_side,current,target");
            Driver.Log(diagnostic ? "Four diagnostic layouts" :
                "Created "+networks.Count+" connected networks, entry gap 6, two wide exits, layout 585");
        }

        private static int Order(Trip a, Trip b) {
            return a.request==b.request ? a.idx.CompareTo(b.idx) : a.request.CompareTo(b.request);
        }

        private static void Prepare(Route route, bool west) {
            route.pos=Position(route.a);
            route.end=Position(route.b);
            float dx=route.end.x-route.pos.x;
            if (Math.Abs(dx-(west ? -168f : 424f))>12f)
                throw new Exception("Merge alignment "+route.pos+" to "+route.end);
        }

        private void ObserveMerge(Merge m,int channel,int t) {
            var test=m.test;
            var route=test.routes[channel];
            var vm=Singleton<VehicleManager>.instance;
            var paths=Singleton<PathManager>.instance.m_pathUnits.m_buffer;
            for (int k=route.active.Count-1;k>=0;k--) {
                var tr=(Journey)route.active[k];
                Vehicle v=vm.m_vehicles.m_buffer[tr.id];
                if ((v.m_flags & Vehicle.Flags.Created)==0 || v.Info!=car || t-tr.admit>6144)
                    throw new Exception("Lost or stalled "+test.Key+" ch "+channel+" at "+tr.progress+" t="+t+
                        " trip="+tr.idx+" admit="+tr.admit+" spawn="+tr.enter+" approach="+tr.approach+
                        " shared="+tr.downstream+" stopped="+tr.stopped+" flags="+v.m_flags);
                if ((v.m_flags & Vehicle.Flags.Spawned)==0) {
                    if (tr.enter>=0) throw new Exception("Unexpected disappearance");
                    continue;
                }
                if (tr.enter<0) tr.enter=t;
                bool west=tr.d==1;
                Vector3 pos=v.GetLastFramePosition();
                float d=(pos.x-route.pos.x)*(west ? -1 : 1);
                if (d<-3 || d-tr.progress>24 || tr.progress-d>2 || d>(west ? 188 : 430))
                    throw new Exception("Unexpected progress "+tr.progress+" to "+d+" "+test.Key+" "+channel);
                tr.progress=d;
                if ((west || d<155) && Math.Abs(pos.z-route.pos.z)>6)
                    throw new Exception("Bad approach "+test.Key);
                if (!west && d>270 && Math.Abs(pos.z-route.end.z)>6)
                    throw new Exception("Wrong shared exit "+test.Key);
                if (v.GetLastFrameVelocity().sqrMagnitude<0.01f) tr.stopped++;
                if (SignalTest && !west) NoteSignal(tr,t,d,v.GetLastFrameVelocity().sqrMagnitude);
                PathUnit.Position here;
                if (v.m_path!=0 && v.m_pathPositionIndex!=255 &&
                    paths[v.m_path].GetPosition(v.m_pathPositionIndex>>1,out here)) {
                    if (tr.approach<0 && here.m_segment==route.segments[1]) tr.approach=t;
                    if (!west && tr.downstream<0 && here.m_segment==m.exitSegment[channel]) {
                        tr.downstream=t;
                        tr.actualLane=here.m_lane;
                    }
                }
                if (d>=(west ? ReverseFinish : MergedFinish) && tr.finish<0) tr.finish=t;
                if (d>=(west ? ReverseExit : MergedExit)) {
                    if (tr.approach<tr.enter || tr.finish<=tr.approach || tr.finish>=t ||
                        (!west && (tr.downstream<=tr.approach || tr.downstream>=tr.finish)))
                        throw new Exception("Invalid arrival "+test.Key+" "+channel+" "+tr.enter+" "+
                                            tr.approach+" "+tr.downstream+" "+tr.finish+" "+t);
                    vm.ReleaseVehicle(tr.id);
                    if ((vm.m_vehicles.m_buffer[tr.id].m_flags & Vehicle.Flags.Created)!=0)
                        throw new Exception("Exit not confirmed");
                    journeys.WriteLine(test.Key+","+tr.idx+","+tr.d+","+tr.request+","+tr.admit+","+tr.enter+
                        ","+tr.approach+","+tr.downstream+","+tr.finish+","+t+","+channel+","+route.segments[1]+
                        ","+m.exitSegment[channel]+","+Mathf.RoundToInt(100*d)+","+tr.stopped+
                        ","+tr.ahead+","+tr.actualLane+","+(west?-1:(int)route.b.m_lane)+
                        (SignalTest ? SignalFields(tr) : ""));
                    route.active.RemoveAt(k);
                    test.complete++;
                    continue;
                }
                // Full same-frame center separation, including both approaches at each merge.
                for (int j=0;j<m.points.Count;j++) {
                    Vector3 delta=m.points[j]-pos;
                    float distance=delta.sqrMagnitude;
                    if (distance<m.minSquared) m.minSquared=distance;
                    float length=car.m_generatedInfo.m_size.z;
                    if (distance<length*length) {
                        m.shortPairs++;
                        if(m.channels[j]==channel) m.like++; else m.unlike++;
                        if(d<214) m.upstream++; else if(d>266) m.downstream++;
                    }
                    m.pairs++;
                }
                m.points.Add(pos);
                m.channels.Add(channel);
            }
        }

        private void SwitchMerge(Merge m,int t) {
            var test=m.test;
            var routes=test.routes;
            if (t%256==0) {
                int[] recent=test.Recent(t);
                test.target=t>=DemandEnd ? test.Initial : Math.Max(2,test.Proposal(t,recent));
                decisions.WriteLine(test.Key+","+t+","+recent[0]+","+recent[1]+","+test.waiting[0].Count+
                                    ","+test.waiting[1].Count+","+m.waitSide.Count+","+test.current+","+test.target);
            }
            if (test.close<0 && test.target!=test.current) {
                test.close=test.current==2 ? 4 : 2;
                test.open=6-test.close;
                test.commanded=t;
                test.emptyAt=-1;
            }
            if (test.close<0) return;
            if (routes[test.open].active.Count!=0) throw new Exception("Direction already occupied");
            if (routes[test.close].active.Count!=0) return;
            if (test.emptyAt<0) {
                test.emptyAt=t;
                Reverse(routes[test.close],routes[test.open]);
            }
            if (t-test.emptyAt<Clearance) return;
            CheckDirection(routes[test.open]);
            var feeder=Singleton<NetManager>.instance.m_segments.m_buffer[m.feeder];
            if ((feeder.m_flags & (NetSegment.Flags.Created|NetSegment.Flags.Invert))!=NetSegment.Flags.Created)
                throw new Exception("Changed merge feeder");
            Vector3 expected=routes[test.open].pos;
            Prepare(routes[test.open],test.open==4);
            if (Vector3.Distance(expected,routes[test.open].pos)>0.15f)
                throw new Exception("Inconsistent origin after reversal "+test.Key+" new channel "+test.open+
                    " expected "+expected+" observed "+routes[test.open].pos);
            int next=test.open==2 ? 3 : 2;
            ushort[] s=routes[test.open].segments;
            swaps.WriteLine(test.Key+","+test.current+","+next+","+test.commanded+","+test.emptyAt+","+t+","+
                            test.close+","+test.open+","+s[0]+","+s[1]+","+s[2]+","+m.feeder);
            test.current=next;
            test.close=-1;
        }

        private void ReleaseMerge(Merge m,int t) {
            var test=m.test;
            var routes=test.routes;
            while (test.released<test.calls.Count && test.calls[test.released].request<=t) {
                var tr=test.calls[test.released++];
                test.waiting[tr.d].Enqueue(tr);
            }
            while (m.releasedSide<m.side.Count && m.side[m.releasedSide].request<=t)
                m.waitSide.Enqueue(m.side[m.releasedSide++]);
            // Same origin dispatcher for all treatments. Prefer the less occupied path
            // to a shared exit, then the less busy approach, then fewer previous releases.
            for (int d=0;d<3;d++) {
                Queue<Trip> q=d==2 ? m.waitSide : test.waiting[d];
                int first=d==0 ? 0 : d==1 ? 3 : 5;
                int count=d==0 ? test.current : d==1 ? 4-test.current : 1;
                while (q.Count>0) {
                    int best=-1, bestCost=int.MaxValue;
                    for (int j=first;j<first+count;j++) {
                        if (test.close==j) continue;
                        var route=routes[j];
                        int n=route.active.Count;
                        if (n>0 && route.active[n-1].progress<test.entryGap) continue;
                        if(m.branchClearance>0 && d!=1 && (m.join==-1 || j==5 || j==m.join)) {
                            int other=m.join==-1?(j==0?5:j==5?0:3-j):(j==5?m.join:5);
                            var active=routes[other].active;
                            if(active.Count>0 && active[active.Count-1].progress<m.branchClearance) continue;
                            if(j==(m.join==-1?0:m.join) && m.waitSide.Count>0) continue;
                        }
                        int load=d!=0 ? n : j==0 ? routes[0].active.Count+routes[5].active.Count :
                            routes[1].active.Count+routes[2].active.Count;
                        if(m.join>=0) load=n+(j==m.join?routes[5].active.Count:0);
                        int cost=100000*load+1000*n+route.used;
                        if (cost<bestCost) {bestCost=cost; best=j;}
                    }
                    if (best<0) break;
                    var link=routes[best];
                    var tr=(Journey)q.Dequeue();
                    if (link.active.Count>0)
                        tr.ahead=Mathf.RoundToInt(100*link.active[link.active.Count-1].progress);
                    tr.id=Admit(link);
                    tr.lane=best;
                    tr.admit=t;
                    link.active.Add(tr);
                    link.used++;
                }
            }
        }

        private void MergeStep() {
            if (tick==160) {
                foreach (var m in networks) {
                    var routes=m.test.routes;
                    for (int j=0;j<6;j++) Prepare(routes[j],j==3 || j==4);
                    if(m.test.Initial!=3) Reverse(routes[2],routes[4]);
                    if(SignalTest) FindLights(m);
                }
            }
            if (tick==StartFrame-16) {
                // Record the reference on the actual outbound curve after inversion.
                // The inward reference above was recorded on the inward curve.
                foreach(var m in networks) {
                    if(m.test.Initial==3) continue;
                    var reverse=m.test.routes[4];
                    CheckDirection(reverse);
                    Prepare(reverse,true);
                }
                Driver.Log("Merge routes ready");
                if(SignalTest) Driver.Log("Fixed signals cycle 256 main 144 side 96 all-red 8+8");
            }
            int t=tick-StartFrame;
            if (t<0) return;
            int count=0;
            bool done=true;
            foreach (var m in networks) {
                var test=m.test;
                m.points.Clear();
                m.channels.Clear();
                for (int j=0;j<6;j++) ObserveMerge(m,j,t);
                if (test.routes[2].active.Count!=0 && test.routes[4].active.Count!=0)
                    throw new Exception("Two-way occupation");
                SwitchMerge(m,t);
                if(SignalTest) SetLights(m,t);
                ReleaseMerge(m,t);
                count+=test.complete;
                if (test.complete!=m.count || test.current!=test.Initial || test.close!=-1) done=false;
            }
            if (t%1024==0) {
                Driver.Log("Merge frame "+t+" checked trips "+count);
                journeys.Flush();
                swaps.Flush();
                decisions.Flush();
            }
            if (t>=DemandEnd && done) {
                CloseData();
                if(SignalTest) SaveSignals();
                using (var writer=new StreamWriter(Path.Combine(Driver.Folder,"spacing.csv"))) {
                    writer.WriteLine("seed,scene,rule,length_cm,min_cm,pair_frames,overlap_frames");
                    foreach (var m in networks) {
                        writer.WriteLine(m.test.Key+","+Mathf.RoundToInt(car.m_generatedInfo.m_size.z*100)+","+
                            Mathf.RoundToInt(Mathf.Sqrt(m.minSquared)*100)+","+m.pairs+","+m.shortPairs);
                        if(batch==200)
                            Driver.Log("Contact "+m.test.Key+" same "+m.like+" other "+m.unlike+
                                       " approach "+m.upstream+" exit "+m.downstream);
                    }
                }
                Driver.Log("COMPLETE merge frame "+t+" checked trips "+count);
                Done=true;
            }
            if (t>StopAt) throw new Exception("Cutoff with unfinished merge trips");
        }
    }
}
