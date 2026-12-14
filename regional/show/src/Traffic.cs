using System;
using System.Collections.Generic;
using ColossalFramework;
using UnityEngine;

namespace TidalBarrier {
    // Adapted from the two-direction trials in study/game/Trials.cs.
    internal sealed partial class RoadRun {
        private sealed class Trip {
            public int idx, d, request, admit, lane, enter=-1, finish=-1, onMiddle=-1, center=-1;
            public ushort id,observed;
            public VehicleInfo model;
            public float progress;
        }

        private sealed class Test {
            public readonly int board;
            public Route[] routes=new Route[6];
            public readonly List<Trip> calls=new List<Trip>();
            public readonly Queue<Trip>[] waiting={new Queue<Trip>(),new Queue<Trip>()};
            public int released,complete,passed,peakQueue,changes,borrowed,before,after;
            public int pairFrames,primaryLane;
            public int[] byDirection=new int[2];
            public int[] peaks=new int[Stage.HistoryCount];
            public long[] directionFrames=new long[2];
            public long entryWait,roadTime,total;
            public float closest=1000;
            public int current=2,target=2,close=-1,open,commanded=-1,emptyAt=-1,delta;
            public string Key {get {return board==0?"fixed":"tidal";}}
            public int Count {get {int n=0;foreach(var r in routes)n+=r.active.Count;return n;} }
            public Test(int number){board=number;}
            public void Reset(Demand profile) {
                if(Count!=0 || close>=0 || current!=2) throw new Exception("Cannot reset an occupied or switched corridor");
                foreach(var r in routes)r.used=0;
                calls.Clear(); waiting[0].Clear();waiting[1].Clear();
                released=complete=passed=peakQueue=changes=borrowed=before=after=pairFrames=0;
                entryWait=roadTime=total=0;closest=1000;
                byDirection[0]=byDirection[1]=0;
                Array.Clear(peaks,0,peaks.Length);
                directionFrames[0]=directionFrames[1]=0;
                target=current=2;open=delta=0;close=commanded=emptyAt=-1;
                primaryLane=profile==Demand.Evening?1:2;
                AddPair(0,Stage.Rise,8,8);
                bool flat=profile==Demand.Balanced;
                AddPair(Stage.Rise,Stage.Ease,flat?39:profile==Demand.Morning?120:10,
                        flat?39:profile==Demand.Morning?10:120);
                AddPair(Stage.Ease,Stage.End,27,27);
                calls.Sort(delegate(Trip a,Trip b) {
                    int c=a.request.CompareTo(b.request);
                    return c==0 ? a.idx.CompareTo(b.idx):c;
                });
                for(int i=0;i<calls.Count;i++)calls[i].idx=i;
            }
            private void AddPair(int start,int end,int inbound,int outbound) {
                // A regular release stream with bounded, repeatable jitter. Equal for both arms.
                for(int d=0;d<2;d++){
                    int n=d==0 ? inbound:outbound;
                    var rng=new System.Random(3917+start+31*d);
                    for(int i=0;i<n;i++){
                        int left=start+(end-start)*i/n, right=start+(end-start)*(i+1)/n;
                        calls.Add(new Trip {idx=calls.Count,d=d,request=left+rng.Next(Math.Max(1,(right-left)*2/3))});
                    }
                }
            }
            public int Recent(int t,int d) {
                int n=0;
                for(int i=released-1;i>=0 && calls[i].request>=t-512;i--)if(calls[i].d==d)n++;
                return n;
            }
            public int Choose(int t,int a,int b) {
                if(board==0||t<512||t>=Stage.End)return 2;
                if(target!=2) {
                    int side=target==3 ? 0:1;
                    if((side==0 ? b:a)<=4 && ((side==0?a:b)>=6||waiting[side].Count>0))return target;
                    return 2;
                }
                if(a>=8 && b<=3 && a>=3*b && waiting[1].Count==0)return 3;
                if(b>=8 && a<=3 && b>=3*a && waiting[0].Count==0)return 1;
                return 2;
            }
            public Metrics Inspect() {
                return new Metrics {Split=current,Arrived=released,Passed=passed,Done=complete,
                    WaitingIn=waiting[0].Count,WaitingOut=waiting[1].Count,Driving=Count,
                    Total=total,EntryWait=entryWait,OnRoad=roadTime,PeakQueue=peakQueue,
                    InTrips=byDirection[0],OutTrips=byDirection[1],
                    InFrames=directionFrames[0],OutFrames=directionFrames[1],
                    Borrowed=borrowed,Original=before,Restored=after};
            }
        }
        private void AssignTracks(Test test, ref int ordinal) {
            test.routes[0] = MakeTrack(ordinal++);
            test.routes[1] = MakeTrack(ordinal++);
            test.routes[4] = MakeTrack(ordinal++);
            test.routes[3] = MakeTrack(ordinal++);
            test.routes[5] = Opposite(test.routes[1]);
            test.routes[2] = Opposite(test.routes[4]);
        }
        private void MeasureSpacing(Test test) {
            foreach (var r in test.routes) for (int i=1; i<r.active.Count; i++) {
                Trip leader = r.active[i-1], follower = r.active[i];
                if (follower.enter < 0) continue;
                if (leader.enter < 0) throw new Exception("Spawn order " + test.Key);
                float gap = leader.progress - follower.progress;
                float length = (leader.model.m_generatedInfo.m_size.z+follower.model.m_generatedInfo.m_size.z)*.5f;
                if (gap < test.closest) test.closest = gap;
                test.pairFrames++;
                if (gap < length) throw new Exception("Car clearance at "+test.Key+" was "+gap);
            }
        }
        private void ReadCars(Test test, Route route, int t) {
            var vs = Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
            var paths=Singleton<PathManager>.instance.m_pathUnits.m_buffer;
            for (int k = route.active.Count - 1; k >= 0; k--) {
                Trip tr = route.active[k];
                var v = vs[tr.id];
                bool present = (v.m_flags & Vehicle.Flags.Created) != 0 && v.Info == tr.model;
                Vector3 pos = v.GetLastFramePosition();
                if (present && Math.Abs(pos.z-route.pos.z) > 1.6f) present = false;
                if (!present) {
                    throw new Exception(test.Key + " lost car " + tr.id + " at " + tr.progress +
                        " lane " + tr.lane + " at t=" + t + " admitted " + tr.admit + " origin " + route.pos +
                        " current " + pos + " target " + v.m_targetPos0 + " flags " + v.m_flags +
                        " path " + v.m_path + " pathindex " + v.m_pathPositionIndex);
                }
                if ((v.m_flags & Vehicle.Flags.Spawned) != 0) {
                    if (tr.enter < 0) tr.enter = t;
                    PathUnit.Position section;
                    if (tr.onMiddle<0 && v.m_path!=0 && v.m_pathPositionIndex!=255 &&
                        paths[v.m_path].GetPosition(v.m_pathPositionIndex>>1,out section) &&
                        section.m_segment==route.segments[1]){
                        tr.observed=section.m_segment;
                        tr.onMiddle=t;
                    }
                    if (Math.Abs(pos.z-route.pos.z)>1.1f) throw new Exception("Car left assigned lane");
                    float distance = (pos.x-route.pos.x) * (tr.d == 0 ? 1f : -1f);
                    if (distance - tr.progress > 24 || distance < tr.progress-.1f || distance < -4 || distance > 188)
                        throw new Exception(test.Key + " unexpected jump " + tr.progress + " -> " + distance);
                    if(test.board==1){
                        float x=pos.x-Stage.Origin.x;
                        float beforeX=route.pos.x-Stage.Origin.x+(tr.d==0?tr.progress:-tr.progress);
                        detectors.Observe(beforeX,x,tr.d,test.current);
                        // Conservative swept envelope. Protect adjacent cars over the whole
                        // travel band even while individual joints have yet to move.
                        if(!truck){
                            float lateral=pos.z-Stage.Origin.z-Stage.Middle(1);
                            float first=Stage.Median(test.current),last=first;
                            if(test.close>=0&&test.emptyAt>=0)last+=Stage.Pitch*test.delta;
                            float edge=Mathf.Clamp(lateral,Mathf.Min(first,last),Mathf.Max(first,last));
                            float free=Mathf.Abs(lateral-edge)-tr.model.m_generatedInfo.m_size.x*.5f-.82f;
                            if(free<=0)throw new Exception("Vehicle within barrier envelope");
                            margin=Mathf.Min(margin,free);
                        }
                    }
                    tr.progress = distance;
                    if(tr.center<0 && (pos.x-Stage.Origin.x)*(tr.d==0?1f:-1f)>=0)tr.center=t;
                    if (distance >= Stage.Finish && tr.finish < 0) {tr.finish = t; test.passed++;}
                    // Use an open exit. No waiting for a parking spot at the dead-end node.
                    // Never remove a car before both independent detector lines.
                    if (distance >= Stage.Exit) {
                        if (tr.finish < 0 || tr.enter < 0 || tr.finish >= t)
                            throw new Exception("Invalid exit " + tr.id);
                        if(tr.onMiddle<tr.enter || tr.onMiddle>=tr.finish || tr.center<=tr.enter || tr.center>=tr.finish)
                            throw new Exception("No middle-segment evidence for "+tr.id);
                        Singleton<VehicleManager>.instance.ReleaseVehicle(tr.id);
                        if ((vs[tr.id].m_flags & Vehicle.Flags.Created) != 0)
                            throw new Exception("Exit not confirmed");
                        // Quantize the signed displacement once. Mono may retain a wider
                        // intermediate if a subtraction is repeated at a half centimetre.
                        int dxCm=Mathf.RoundToInt((pos.x-route.pos.x)*100f);
                        if(Math.Abs(Math.Abs(dxCm)-Mathf.RoundToInt(distance*100f))>1 ||
                           (tr.d==0)!=(dxCm>0))throw new Exception("Signed travel mismatch");
                        journeys.WriteLine(test.Key + "," + tr.idx + "," + tr.d + "," + tr.request + "," +
                            tr.admit + "," + tr.enter + "," + tr.finish + "," + t + "," + tr.lane + "," +
                            Math.Abs(dxCm) + "," + tr.observed+","+tr.model.name+","+
                            tr.onMiddle+","+tr.center+","+dxCm+","+tr.id);
                        test.total+=tr.finish-tr.request;
                        test.byDirection[tr.d]++;
                        test.directionFrames[tr.d]+=tr.finish-tr.request;
                        test.roadTime+=tr.finish-tr.enter;
                        test.entryWait+=tr.enter-tr.request;
                        route.active.RemoveAt(k);
                        test.complete++;
                        continue;
                    }
                }
                if (t-tr.admit > 2048) throw new Exception(test.Key + " stalled " + tr.id + " at " + tr.progress);
            }
        }
        private void Submit(Test test, int t) {
            for (int d=0; d<2; d++) {
                Queue<Trip> q = test.waiting[d];
                int count = d == 0 ? test.current : 4-test.current;
                while (q.Count > 0) {
                    int selected = -1;
                    for (int j = 3*d; j < 3*d + count; j++) {
                        if (j == test.close) continue;
                        var route = test.routes[j];
                        int n = route.active.Count;
                        // Hold the request until the leading car has crossed the common release gap.
                        if (n>0 && route.active[n-1].progress < Stage.EntryGap) continue;
                        if (selected < 0 || route.used < test.routes[selected].used) selected = j;
                    }
                    if (selected < 0) break;
                    var link = test.routes[selected];
                    var tr = q.Dequeue();
                    tr.model=fleet[(tr.idx*7 + tr.request%13) % fleet.Length];
                    tr.id = Admit(link,tr.model);
                    tr.lane = selected;
                    tr.admit = t;
                    link.active.Add(tr);
                    link.used++;
                    if (selected==2 || selected==5) test.borrowed++;
                    if (Stage.Physical(selected)==test.primaryLane && selected!=2 && selected!=5) {
                        if(test.changes==0) test.before++;
                        if(test.changes>=2) test.after++;
                    }
                }
            }
        }
    }
}
