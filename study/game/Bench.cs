using System;
using System.Collections.Generic;
using System.IO;
using ColossalFramework;
using ColossalFramework.Math;
using UnityEngine;

namespace TidalStudy {
    // A disconnected test link in the unsaved scenario. All motion is handled by game AI.
    public sealed partial class Bench : ISimulationManager {
        public volatile bool Done, Closing;
        private ThreadProfiler profiler = new ThreadProfiler();
        public string GetName() { return "Tidal test"; }
        public ThreadProfiler GetSimulationProfiler() { return profiler; }
        public void EarlyUpdateData() {}
        public void UpdateData(SimulationManager.UpdateMode mode) {}
        public void LateUpdateData(SimulationManager.UpdateMode mode) {}
        public void GetData(FastList<ColossalFramework.IO.IDataContainer> data) {}
        private int tick = -1;
        private uint prior;
        private VehicleInfo car;
        private NetInfo road;
        private Randomizer random;
#if !TIDAL_MERGE
        private ushort carId;
        private Route track;
#endif
        public Bench(Driver driver, int seed, bool probe) {
            batch = seed;
            isProbe = probe;
            random = new Randomizer(seed);
        }

        public void SimulationStep(int subStep) {
            if (Closing || Done || subStep <= 0) return;
            try {
                var sm = Singleton<SimulationManager>.instance;
                uint frame = sm.m_currentFrameIndex;
                if (frame == prior) return;
                if (tick >= 0 && frame - prior != 1) throw new Exception("Non-consecutive frames " + prior + " to " + frame);
                prior = frame;
                tick++;
                if (tick == 0) {
                    Driver.Log("Bench start " + frame + " substep " + subStep);
                    road = PrefabCollection<NetInfo>.FindLoaded("HighwayRamp");
                    if (road == null) throw new InvalidOperationException("No ramp");
                    for (uint i = 0; i < PrefabCollection<VehicleInfo>.LoadedCount(); ++i) {
                        var v = PrefabCollection<VehicleInfo>.GetLoaded(i);
                        if (v != null && v.m_vehicleAI is PassengerCarAI && v.m_vehicleType == VehicleInfo.VehicleType.Car) {
                            car = v;
                            break;
                        }
                    }
                    if (car == null) throw new InvalidOperationException("No car");
                    Driver.Log("Vehicle " + car.name + " controller " + car.m_vehicleAI.GetType().Name);
#if TIDAL_MERGE
                    BuildMerges();
#else
                    if (isProbe) track = MakeTrack(0); else BuildCases();
#endif
                }
#if TIDAL_MERGE
                MergeStep();
#else
                if (!isProbe) { TestStep(); return; }
                if (tick == 96) Ready(track);
                if (tick == 100) carId = Admit(track);
                if (tick >= 100 && tick % 8 == 0) {
                    var v = Singleton<VehicleManager>.instance.m_vehicles.m_buffer[carId];
                    Driver.Log(tick + " car " + carId + " flags " + v.m_flags + " path " + v.m_path +
                        " p " + v.m_pathPositionIndex + " xyz " + v.GetLastFramePosition() + " v " +
                        v.GetLastFrameVelocity().magnitude);
                    if ((v.m_flags & Vehicle.Flags.Created) == 0) Done = true;
                }
                if (tick >= 2400) Done = true;
#endif
            } catch (Exception ex) { Driver.Log("Bench FAILED " + ex); CloseData(); Done = true; }
        }

        private class Route {
            public PathUnit.Position a, b;
            public Vector3 pos, end;
            public ushort[] segments;
            public bool inverted;
            public readonly List<Trip> active = new List<Trip>();
            public int used;
        }

        private Route MakeTrack(int index) {
            var sm = Singleton<SimulationManager>.instance;
            var nm = Singleton<NetManager>.instance;
            bool backward = !isProbe && index % 4 >= 2;
            var start = isProbe ? new Vector3(4300,220,4400) :
                new Vector3(4900 + (backward ? 192 : 0), 220, -5000 + index * 32);
            var dir = backward ? Vector3.left : Vector3.right;
            var segments = new ushort[3];
            ushort prev = 0;
            for (int n = 0; n <= segments.Length; n++) {
                ushort node;
                if (!nm.CreateNode(out node, ref random, road, start + n * 64f * dir,
                                   sm.m_currentBuildIndex++)) throw new Exception("Node creation failed");
                if (n > 0) {
                    uint build = sm.m_currentBuildIndex++;
                    if (!nm.CreateSegment(out segments[n-1], ref random, road, prev, node,
                        dir, -dir, build, build, false)) throw new Exception("Segment creation failed");
                }
                prev = node;
            }
            int lane = -1;
            for (int i = 0; i < road.m_lanes.Length; i++) {
                if ((road.m_lanes[i].m_vehicleType & VehicleInfo.VehicleType.Car) == 0) continue;
                if (lane >= 0) throw new Exception("Need just one car lane");
                lane = i;
            }
            if (lane < 0) throw new Exception("Missing lane");
            var result = new Route {segments = segments};
            result.a = new PathUnit.Position { m_segment = segments[0], m_lane = (byte)lane, m_offset = 60 };
            result.b = new PathUnit.Position { m_segment = segments[segments.Length-1], m_lane = (byte)lane, m_offset = 220 };
            return result;
        }

        private static Route Opposite(Route r) {
            return new Route {
                segments = r.segments, inverted = true,
                a = new PathUnit.Position {m_segment = r.b.m_segment, m_lane = r.b.m_lane, m_offset = 195},
                b = new PathUnit.Position {m_segment = r.a.m_segment, m_lane = r.a.m_lane, m_offset = 35}
            };
        }

        private static void CheckDirection(Route r) {
            var buffer = Singleton<NetManager>.instance.m_segments.m_buffer;
            foreach (ushort id in r.segments) {
                NetSegment seg = buffer[id];
                bool reverse = (seg.m_flags & NetSegment.Flags.Invert) != 0;
                if (reverse != r.inverted || (seg.m_flags & NetSegment.Flags.Created) == 0 ||
                    seg.m_lanes == 0) throw new Exception("Unexpected road state at " + id);
            }
        }

        private static void Reverse(Route active, Route next) {
            if (active.segments != next.segments || active.inverted == next.inverted ||
                active.active.Count != 0 || next.active.Count != 0)
                throw new Exception("Invalid reversal");
            CheckDirection(active);
            var nm = Singleton<NetManager>.instance;
            foreach (ushort id in active.segments) {
                nm.m_segments.m_buffer[id].m_flags ^= NetSegment.Flags.Invert;
                nm.UpdateSegment(id);
                nm.UpdateNode(nm.m_segments.m_buffer[id].m_startNode);
                nm.UpdateNode(nm.m_segments.m_buffer[id].m_endNode);
            }
            CheckDirection(next);
        }

        private static void Ready(Route result) {
            result.pos = Position(result.a);
            result.end = Position(result.b);
            float len = Vector3.Distance(result.pos,result.end);
            if (Math.Abs(len - 176.2f) > 1f) throw new Exception("Route geometry unavailable: " + len);
        }

        private static Vector3 Position(PathUnit.Position p) {
            var nm = Singleton<NetManager>.instance;
            uint l = nm.m_segments.m_buffer[p.m_segment].m_lanes;
            for (int n = 0; n < p.m_lane; n++) l = nm.m_lanes.m_buffer[l].m_nextLane;
            if (l == 0) throw new Exception("Missing lane geometry");
            return nm.m_lanes.m_buffer[l].CalculatePosition(p.m_offset / 255f);
        }

        private ushort Admit(Route r) {
            CheckDirection(r);
            var vm = Singleton<VehicleManager>.instance;
            var pm = Singleton<PathManager>.instance;
            uint unit;
            if (!pm.CreatePath(out unit,ref random,Singleton<SimulationManager>.instance.m_currentBuildIndex,
                r.a,r.b,NetInfo.LaneType.Vehicle,VehicleInfo.VehicleType.Car,
                VehicleInfo.VehicleCategory.PassengerCar,2000f)) throw new Exception("Path creation failed");
            ushort id;
            if (!vm.CreateVehicle(out id,ref random,car,r.pos,TransferManager.TransferReason.None,
                false,false)) { pm.ReleasePath(unit); throw new Exception("Vehicle creation failed"); }
            var f = new Vehicle.Frame(r.pos,Quaternion.LookRotation((r.end - r.pos).normalized));
            vm.m_vehicles.m_buffer[id].m_frame0 = vm.m_vehicles.m_buffer[id].m_frame1 =
                vm.m_vehicles.m_buffer[id].m_frame2 = vm.m_vehicles.m_buffer[id].m_frame3 = f;
            var initial = new Vector4(r.pos.x, r.pos.y, r.pos.z, 2f);
            for (int j = 0; j < 4; j++) vm.m_vehicles.m_buffer[id].SetTargetPos(j, initial);
            vm.m_vehicles.m_buffer[id].m_lastPathOffset = r.a.m_offset;
            vm.m_vehicles.m_buffer[id].m_path = unit;
            vm.m_vehicles.m_buffer[id].m_flags |= Vehicle.Flags.WaitingPath;
            return id;
        }
    }
}
