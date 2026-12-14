using System;
using System.Collections.Generic;
using ColossalFramework;
using ColossalFramework.Math;
using UnityEngine;

// Derived from study/game/Bench.cs and Trials.cs. Only the private scenario creates roads.
namespace TidalBarrier {
    internal sealed partial class RoadRun : ISimulationManager {
        private VehicleInfo car;
        private VehicleInfo[] fleet;
        private NetInfo road;
        private Randomizer random;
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
            bool backward=index%4>=2;
            var start=Stage.Origin+new Vector3(backward ? 96f : -96f,0,Stage.Lane(index/4,index%4));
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

        private ushort Admit(Route r,VehicleInfo model) {
            CheckDirection(r);
            var vm = Singleton<VehicleManager>.instance;
            var pm = Singleton<PathManager>.instance;
            uint unit;
            if (!pm.CreatePath(out unit,ref random,Singleton<SimulationManager>.instance.m_currentBuildIndex,
                r.a,r.b,NetInfo.LaneType.Vehicle,VehicleInfo.VehicleType.Car,
                VehicleInfo.VehicleCategory.PassengerCar,2000f)) throw new Exception("Path creation failed");
            ushort id;
            if (!vm.CreateVehicle(out id,ref random,model,r.pos,TransferManager.TransferReason.None,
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
