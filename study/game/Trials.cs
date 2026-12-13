using System;
using System.Collections.Generic;
using System.IO;
using ColossalFramework;
using UnityEngine;

namespace TidalStudy {
    public sealed partial class Bench {
        // Each middle track has two route definitions on the same segment IDs.
        // Only these isolated test roads may change direction.
        private const int Horizon = 11264, Block = 3072, First = 1280, Second = 5888;
        private const int StartFrame = 256, Clearance = 64, ExitMeter = 64;
        private const float EntrySpace = 22f, FinishLine = 150f, ExitLine = 165f;
        private bool isProbe;
        private int batch;
        private readonly List<Test> cases = new List<Test>();
        private StreamWriter journeys, swaps, decisions;
        private static readonly string[] Names = {"on_time","late","balanced","limited"};
        private static readonly string[] Rules = {"fixed","clock","live","aware","fixed3","fixed1"};

        private class Trip {
            public int idx, d, request, admit, lane, enter = -1, finish = -1;
            public ushort id;
            public float progress;
        }

        private class Test {
            public int seed, condition, rule, meterInterval;
            public int pairFrames, overlaps;
            public float closest = 1000f;
            public int am = 3, pm = 1;
            public float entryGap = EntrySpace;
            public string label;
            public Route[] routes = new Route[6];
            public List<Trip> calls = new List<Trip>();
            public Queue<Trip>[] waiting = {new Queue<Trip>(), new Queue<Trip>()};
            public int[] nextMeter = {0, 0};
            public int released, complete;
            public int current = 2, target = 2, proposed = 2;
            public int Initial { get { return rule == 4 ? 3 : rule == 5 ? 1 : 2; } }
            public int close = -1, open, commanded, emptyAt = -1, delta;
            public string Key { get { return seed + "," + (label ?? Names[condition]) + "," + Rules[rule]; } }
            public void Demand(int seedId, int conditionId, int policyId) {
                seed = seedId;
                condition = conditionId;
                rule = policyId;
                meterInterval = condition == 3 ? ExitMeter : 0;
                current = target = proposed = Initial;
                var generator = new System.Random(seedId);
                for (int t = 0; t < Horizon; t += 256)
                    for (int d = 0; d < 2; d++)
                        calls.Add(new Trip { idx = calls.Count, d = d, request = t + generator.Next(256) });
                for (int period = 0; period < 2; period++) {
                    int start = (period == 0 ? First : Second) + (condition == 1 ? 1024 : 0);
                    for (int n = 0; n < 60; n++) {
                        int d = condition == 2 ? n % 2 : period;
                        calls.Add(new Trip { idx = calls.Count, d = d, request = start + generator.Next(Block) });
                    }
                }
                calls.Sort(delegate(Trip a, Trip b) {
                    int c = a.request.CompareTo(b.request);
                    return c == 0 ? a.idx.CompareTo(b.idx) : c;
                });
            }
            public int[] Recent(int t) {
                int[] recent = new int[2];
                for (int i=released-1; i>=0 && calls[i].request >= t-512; i--)
                    recent[calls[i].d]++;
                return recent;
            }
            public int Proposal(int t, int[] recent) {
                if (rule >= 4 || rule == 0 || t >= Horizon) return Initial;
                if (rule == 1) {
                    if (t >= First && t < First + Block) return am;
                    if (t >= Second && t < Second + Block) return pm;
                    return 2;
                }
                // A binding receiving meter is visible to the regional controller.
                if (meterInterval >= ExitMeter || t < 512) return 2;
                if (rule == 3) {
                    // Keep the lane until the heavy queue clears or counterflow grows.
                    if (target != 2) {
                        int side = target == 3 ? 0 : 1;
                        if (recent[1-side] <= 4 && (recent[side] >= 6 || waiting[side].Count > 0))
                            return target;
                        return 2;
                    }
                    for (int side = 0; side < 2; side++)
                        if (recent[side] >= 8 && recent[1-side] <= 3 &&
                            recent[side] >= 3*recent[1-side] && waiting[1-side].Count == 0)
                            return side == 0 ? 3 : 1;
                    return 2;
                }
                if (recent[0] >= 9 && recent[1] <= 4) return 3;
                if (recent[1] >= 9 && recent[0] <= 4) return 1;
                return 2;
            }
        }

        private void AssignTracks(Test test, ref int ordinal) {
            test.routes[0] = MakeTrack(ordinal++);
            test.routes[1] = MakeTrack(ordinal++);
            test.routes[4] = MakeTrack(ordinal++);
            test.routes[3] = MakeTrack(ordinal++);
            test.routes[5] = Opposite(test.routes[1]);
            test.routes[2] = Opposite(test.routes[4]);
            cases.Add(test);
        }

        private void ReadPlans(ref int ordinal) {
            Test test = null;
            string[] lines = File.ReadAllLines(Path.Combine(Driver.Folder, "requests.csv"));
            for (int i=1; i<lines.Length; i++) {
                string[] row = lines[i].Split(',');
                string key = row[0] + "," + row[1] + "," + row[2];
                if (test == null || test.Key != key) {
                    test = new Test {seed=int.Parse(row[0]), label=row[1], rule=Array.IndexOf(Rules,row[2]),
                        am=int.Parse(row[3]), pm=int.Parse(row[4]), entryGap=int.Parse(row[5])};
                    if (test.rule < 0 || test.rule > 3 || test.am < 1 || test.am > 3 ||
                        test.pm < 1 || test.pm > 3 || test.entryGap > 27 ||
                        (batch<106 ? test.entryGap<12 : batch>=120 ? test.entryGap<6 :
                         test.entryGap!=(batch<111 ? 0 : -1)) ||
                        cases.Count >= 80) throw new Exception("Invalid replay configuration");
                    if (test.entryGap < 0) test.entryGap = car.m_generatedInfo.m_size.z;
                    AssignTracks(test,ref ordinal);
                }
                Trip tr = new Trip {idx=int.Parse(row[6]), d=int.Parse(row[7]), request=int.Parse(row[8])};
                if (tr.idx != test.calls.Count || tr.d < 0 || tr.d > 1 || tr.request < 0 || tr.request >= Horizon)
                    throw new Exception("Invalid replay input");
                test.calls.Add(tr);
            }
            if (cases.Count == 0) throw new Exception("No cases");
            foreach (var c in cases) c.calls.Sort(delegate(Trip a, Trip b) {
                int order = a.request.CompareTo(b.request);
                return order == 0 ? a.idx.CompareTo(b.idx) : order;
            });
        }

        private void BuildCases() {
            int repeats = batch == 0 ? 1 : batch < 0 ? 3 : 4;
            int variants = batch < 0 ? Rules.Length : 4;
            int ordinal = 0;
            if (batch >= 101) ReadPlans(ref ordinal);
            else for (int i = 0; i < repeats; i++) {
                int seed = batch == 0 ? 29 : batch < 0 ? 50 + i : 1000 + (batch-1) * repeats + i;
                for (int condition = 0; condition < Names.Length; condition++) {
                    for (int k = 0; k < variants; k++) {
                        // Rotate policy assignment to physical rig locations across seeds.
                        int rule = (seed + k + condition) % variants;
                        var test = new Test();
                        test.Demand(seed,condition,rule);
                        AssignTracks(test, ref ordinal);
                    }
                }
            }
            Driver.Log("Created " + cases.Count + " isolated rigs, " + ordinal + " physical tracks");
            journeys = new StreamWriter(Path.Combine(Driver.Folder, "trips.csv"));
            journeys.WriteLine("seed,scene,rule,trip,direction,request,admit,spawn,finish,retire,channel,end_cm,segment");
            swaps = new StreamWriter(Path.Combine(Driver.Folder, "switches.csv"));
            swaps.WriteLine("seed,scene,rule,old_in,new_in,closed,empty,opened,from_channel,to_channel,segment1,segment2,segment3,reverse");
            decisions = new StreamWriter(Path.Combine(Driver.Folder, "decisions.csv"));
            decisions.WriteLine("seed,scene,rule,time,n_in,n_out,q_in,q_out,meter,current,proposal,target");
        }

        private void CloseData() {
            if (journeys != null) { journeys.Close(); journeys = null; }
            if (swaps != null) { swaps.Close(); swaps = null; }
            if (decisions != null) { decisions.Close(); decisions = null; }
        }

        private void TestStep() {
            if (tick == 160) {
                foreach (var test in cases) foreach (var route in test.routes) Ready(route);
                foreach (var test in cases) {
                    if (test.Initial == 3) Reverse(test.routes[4],test.routes[2]);
                    if (test.Initial == 1) Reverse(test.routes[1],test.routes[5]);
                }
                Driver.Log("All route lengths verified");
            }
            int t = tick - StartFrame;
            if (t < 0) return;
            bool all = true;
            int complete = 0;
            foreach (var test in cases) {
                for (int j = 0; j < 6; j++) ReadCars(test, test.routes[j], t);
                if (batch >= 106) MeasureSpacing(test);
                if ((test.routes[1].active.Count != 0 && test.routes[5].active.Count != 0) ||
                    (test.routes[2].active.Count != 0 && test.routes[4].active.Count != 0))
                    throw new Exception(test.Key + " conflicting vehicle occupancy");
                Reallocate(test,t);
                while (test.released < test.calls.Count && test.calls[test.released].request <= t) {
                    Trip tr = test.calls[test.released++];
                    test.waiting[tr.d].Enqueue(tr);
                }
                Submit(test,t);
                complete += test.complete;
                if (test.complete != test.calls.Count || test.current != test.Initial || test.close != -1) all = false;
            }
            if (t % 1024 == 0) {
                Driver.Log("Trial frame " + t + " checked trips " + complete);
                journeys.Flush();
                swaps.Flush();
                decisions.Flush();
            }
            if (t >= Horizon && all) {
                CloseData();
                if (batch >= 106) {
                    using (var output = new StreamWriter(Path.Combine(Driver.Folder,"spacing.csv"))) {
                        output.WriteLine("seed,scene,rule,length_cm,min_cm,pair_frames,overlap_frames");
                        foreach (var test in cases)
                            output.WriteLine(test.Key + "," + Mathf.RoundToInt(car.m_generatedInfo.m_size.z*100f) +
                                "," + Mathf.RoundToInt(test.closest*100f) + "," + test.pairFrames + "," + test.overlaps);
                    }
                }
                Driver.Log("COMPLETE trial frame " + t + " checked trips " + complete);
                Done = true;
            }
            if (t > Horizon + 8192) throw new Exception("Incomplete experiment at common cutoff");
        }

        private void MeasureSpacing(Test test) {
            float length = car.m_generatedInfo.m_size.z;
            foreach (var r in test.routes) for (int i=1; i<r.active.Count; i++) {
                Trip leader = r.active[i-1], follower = r.active[i];
                if (follower.enter < 0) continue;
                if (leader.enter < 0) throw new Exception("Spawn order " + test.Key);
                float gap = leader.progress - follower.progress;
                if (gap < test.closest) test.closest = gap;
                test.pairFrames++;
                if (gap < length) test.overlaps++;
            }
        }

        private void ReadCars(Test test, Route route, int t) {
            var vs = Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
            for (int k = route.active.Count - 1; k >= 0; k--) {
                Trip tr = route.active[k];
                var v = vs[tr.id];
                bool present = (v.m_flags & Vehicle.Flags.Created) != 0 && v.Info == car;
                Vector3 pos = v.GetLastFramePosition();
                if (present && Math.Abs(pos.z-route.pos.z) > 6) present = false;
                if (!present) {
                    throw new Exception(test.Key + " lost car " + tr.id + " at " + tr.progress +
                        " lane " + tr.lane + " at t=" + t + " admitted " + tr.admit + " origin " + route.pos +
                        " current " + pos + " target " + v.m_targetPos0 + " flags " + v.m_flags +
                        " path " + v.m_path + " pathindex " + v.m_pathPositionIndex);
                }
                if ((v.m_flags & Vehicle.Flags.Spawned) != 0) {
                    if (tr.enter < 0) tr.enter = t;
                    float distance = (pos.x-route.pos.x) * (tr.d == 0 ? 1f : -1f);
                    if (distance - tr.progress > 24 || distance < -4 || distance > 188)
                        throw new Exception(test.Key + " unexpected jump " + tr.progress + " -> " + distance);
                    tr.progress = distance;
                    if (distance >= FinishLine && tr.finish < 0) tr.finish = t;
                    // Use an open exit. No waiting for a parking spot at the dead-end node.
                    // Never remove a car before both independent detector lines.
                    if (distance >= ExitLine) {
                        if (tr.finish < 0 || tr.enter < 0 || tr.finish >= t)
                            throw new Exception("Invalid exit " + tr.id);
                        Singleton<VehicleManager>.instance.ReleaseVehicle(tr.id);
                        if ((vs[tr.id].m_flags & Vehicle.Flags.Created) != 0)
                            throw new Exception("Exit not confirmed");
                        journeys.WriteLine(test.Key + "," + tr.idx + "," + tr.d + "," + tr.request + "," +
                            tr.admit + "," + tr.enter + "," + tr.finish + "," + t + "," + tr.lane + "," +
                            Mathf.RoundToInt(distance*100f) + "," + route.segments[1]);
                        route.active.RemoveAt(k);
                        test.complete++;
                        continue;
                    }
                }
                if (t-tr.admit > 2048) throw new Exception(test.Key + " stalled " + tr.id + " at " + tr.progress);
            }
        }

        private void Reallocate(Test test, int t) {
            if (t % 256 == 0) {
                int[] recent = test.Recent(t);
                int proposed = test.Proposal(t, recent);
                if (test.rule != 2 || proposed == test.proposed || t >= Horizon)
                    test.target = proposed;
                test.proposed = proposed;
                decisions.WriteLine(test.Key + "," + t + "," + recent[0] + "," + recent[1] + "," +
                    test.waiting[0].Count + "," + test.waiting[1].Count + "," + test.meterInterval + "," +
                    test.current + "," + proposed + "," + test.target);
            }
            if (test.close < 0 && test.current != test.target) {
                test.delta = test.target > test.current ? 1 : -1;
                int channel = Math.Min(test.current, test.current + test.delta);
                test.close = test.delta > 0 ? 6 - channel : channel;
                test.open = 6 - test.close;
                test.commanded = t;
                test.emptyAt = -1;
            }
            if (test.close < 0) return;
            if (test.routes[test.open].active.Count != 0)
                throw new Exception(test.Key + " reserved direction occupied");
            if (test.routes[test.close].active.Count != 0) return;
            Route from = test.routes[test.close], to = test.routes[test.open];
            if (test.emptyAt < 0) {
                test.emptyAt = t;
                Reverse(from, to);
            }
            if (t - test.emptyAt < Clearance) return;
            CheckDirection(to);
            Vector3 expected = to.pos;
            Ready(to);
            if (Vector3.Distance(expected, to.pos) > 0.15f)
                throw new Exception("Reversal moved centerline " + expected + " to " + to.pos);
            int after = test.current + test.delta;
            swaps.WriteLine(test.Key + "," + test.current + "," + after + "," + test.commanded + "," +
                test.emptyAt + "," + t + "," + test.close + "," + test.open + "," +
                to.segments[0] + "," + to.segments[1] + "," + to.segments[2] + "," +
                (to.inverted ? 1 : 0));
            test.current = after;
            test.close = -1;
        }

        private void Submit(Test test, int t) {
            for (int d=0; d<2; d++) {
                Queue<Trip> q = test.waiting[d];
                int count = d == 0 ? test.current : 4-test.current;
                while (q.Count > 0 && t >= test.nextMeter[d]) {
                    int selected = -1;
                    for (int j = 3*d; j < 3*d + count; j++) {
                        if (j == test.close) continue;
                        var route = test.routes[j];
                        int n = route.active.Count;
                        // With no imposed spacing, queue a single vehicle pending game spawn.
                        if (n > 0 && (test.entryGap == 0 ? route.active[n-1].enter < 0 :
                                     route.active[n-1].progress < test.entryGap)) continue;
                        if (selected < 0 || route.used < test.routes[selected].used) selected = j;
                    }
                    if (selected < 0) break;
                    var link = test.routes[selected];
                    var tr = q.Dequeue();
                    tr.id = Admit(link);
                    tr.lane = selected;
                    tr.admit = t;
                    link.active.Add(tr);
                    link.used++;
                    test.nextMeter[d] = t + test.meterInterval;
                }
            }
        }
    }
}
