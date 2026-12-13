// Local, opt-in, unsaved Cities: Skylines 1 study. No patches and no save writes.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using ColossalFramework;
using ColossalFramework.Packaging;
using ICities;
using UnityEngine;

namespace TidalStudy {
    public sealed class StudyMod : IUserMod {
        public string Name { get { return "Tidal | corridor study"; } }
        public string Description { get { return "Inactive unless launched by the local Tidal study runner."; } }
        public StudyMod() {
            string folder = Environment.GetEnvironmentVariable("TIDAL_STUDY_OUTPUT");
            if (string.IsNullOrEmpty(folder) || !Directory.Exists(folder) || Driver.Started) return;
            if (!File.Exists(Path.Combine(folder, "armed.txt"))) return;
            Driver.Started = true;
            Driver.Folder = folder;
            Driver.Log("Starting " + BuildConfig.applicationVersionFull);
            var obj = new GameObject("Tidal scenario study");
            UnityEngine.Object.DontDestroyOnLoad(obj);
            obj.AddComponent<Driver>();
        }
    }

    public sealed partial class Driver : MonoBehaviour {
        public static bool Started;
        public static string Folder;
        private static string FileAt(string name) { return Path.Combine(Folder, name); }
        public static void Log(string value) {
            lock (typeof(Driver)) {
                File.AppendAllText(FileAt("run.txt"), DateTime.UtcNow.ToString("s") + " " + value + "\n");
            }
        }

        private volatile int stage;
        private string mode;
        private int seed;
        private Bench bench;
        private float began;
        private volatile bool busy, finished;
        private uint first, last;
        private int samples;
        private StreamWriter trace, census;
        private const uint Duration = 4096;
        private const int Stride = 8;
        private void Start() {
            began = Time.realtimeSinceStartup;
            string[] settings = File.ReadAllLines(FileAt("armed.txt"));
            mode = settings[0];
            seed = int.Parse(settings[1]);
            Application.runInBackground = true;
            Log("Driver ready " + mode + " seed " + seed);
        }

        private void Update() {
            try {
                if (stage < 0) return;
                if (finished || File.Exists(FileAt("stop.txt")) || Time.realtimeSinceStartup - began > 520f) {
                    if (busy) return;
                    if (!finished) Log("Stopped before completion");
                    End();
                    return;
                }
                if (stage == 0) {
                    if (Time.realtimeSinceStartup - began < 34f || !Singleton<LoadingManager>.exists) return;
                    if (Singleton<LoadingManager>.instance.m_currentlyLoading) return;
                    Boot();
                } else if (stage == 1) {
                    var loader = Singleton<LoadingManager>.instance;
                    if (loader.m_currentlyLoading || !loader.m_loadingComplete) return;
                    var sm = Singleton<SimulationManager>.instance;
                    Log("Map loaded, mode " + sm.m_metaData.m_updateMode + " frame " + sm.m_currentFrameIndex);
                    if (mode == "census" || mode == "watch") {
                        SimulationManager.RegisterSimulationManager(new Census(this));
                    } else {
                        bench = new Bench(this, seed, mode == "probe");
                        SimulationManager.RegisterSimulationManager(bench);
                    }
                    sm.SimulationPaused = false;
                    sm.SelectedSimulationSpeed = 3;
                    stage = (mode == "census" || mode == "watch") ? 2 : 3;
                } else if (stage == 3 && bench != null) {
                    if (bench.Done) finished = true;
                    if (Singleton<SimulationManager>.instance.SimulationPaused)
                        Singleton<SimulationManager>.instance.SimulationPaused = false;
                } else if (stage == 2) {
                    if (Singleton<SimulationManager>.instance.SimulationPaused)
                        Singleton<SimulationManager>.instance.SimulationPaused = false;
                }
            } catch (Exception ex) { Log("FAILED: " + ex); End(); }
        }

        private void Boot() {
            var loader = Singleton<LoadingManager>.instance;
            Log("Mass Transit available " + SteamHelper.IsDLCAvailable(SteamHelper.DLC.InMotionDLC));
            if (!SteamHelper.IsDLCAvailable(SteamHelper.DLC.InMotionDLC))
                throw new InvalidOperationException("Mass Transit is required");
            foreach (var asset in PackageManager.FilterAssets(UserAssetType.ScenarioMetaData)) {
                if (!string.Equals(Path.GetFileName(asset.package.packagePath), "Fix the Traffic.crp",
                                   StringComparison.OrdinalIgnoreCase)) continue;
                var meta = asset.Instantiate<ScenarioMetaData>();
                if (!meta.getBuiltin) throw new InvalidOperationException("Not a built-in scenario");
                Log("Scenario " + asset.fullName + " environment " + meta.getEnvironment);
                var request = new SimulationMetaData();
                request.m_updateMode = SimulationManager.UpdateMode.NewGameFromScenario;
                request.m_environment = meta.getEnvironment;
                request.m_CityName = "Tidal controlled test";
                request.m_ScenarioAsset = asset.fullName;
                request.m_ScenarioName = meta.scenarioName;
                request.m_disableAchievements = SimulationMetaData.MetaBool.True;
                request.m_invertTraffic = meta.invertTraffic ? SimulationMetaData.MetaBool.True : SimulationMetaData.MetaBool.False;
                stage = 1;
                loader.LoadLevel(meta.assetRef, "Game", "InGame", request, false);
                return;
            }
            throw new InvalidOperationException("No built-in Fix the Traffic scenario available");
        }

        private void End() {
            stage = -1;
            if (trace != null) trace.Close();
            if (census != null) census.Close();
            if (bench != null) bench.Closing = true;
            Log("Exit after " + samples + " observations");
            Application.Quit();
        }

        private sealed class Census : ISimulationManager {
            private Driver host;
            private ThreadProfiler profiler = new ThreadProfiler();
            public Census(Driver host) { this.host = host; }
            public string GetName() { return "Tidal census"; }
            public ThreadProfiler GetSimulationProfiler() { return profiler; }
            public void EarlyUpdateData() {}
            public void UpdateData(SimulationManager.UpdateMode mode) {}
            public void LateUpdateData(SimulationManager.UpdateMode mode) {}
            public void GetData(FastList<ColossalFramework.IO.IDataContainer> data) {}
            public void SimulationStep(int subStep) {
                if (subStep <= 0 || host.stage != 2 || host.finished) return;
                uint frame = Singleton<SimulationManager>.instance.m_currentFrameIndex;
                if (host.samples > 0 && frame - host.last < Stride) return;
                host.busy = true;
                if(host.mode=="watch") host.WatchJunction();
                else host.Observe();
            }
        }

        private void Observe() {
            try {
                var sm = Singleton<SimulationManager>.instance;
                var vm = Singleton<VehicleManager>.instance;
                var net = Singleton<NetManager>.instance;
                uint now = sm.m_currentFrameIndex;
                if (samples == 0) {
                    first = now;
                    DumpRoads(net);
                    census = new StreamWriter(FileAt("census.csv"));
                    census.WriteLine("frame,population,active_cars,tracked_cars,standing_cars");
                    trace = new StreamWriter(FileAt("cars.csv"));
                    trace.WriteLine("frame,id,segment,lane,offset,speed100,origin,destination,path");
                    Log("First census frame " + first + " segments " + net.m_segmentCount);
                }
                last = now;
                uint t = now - first;
                int active = 0, tracked = 0, stopped = 0;
                var vs = vm.m_vehicles.m_buffer;
                var paths = Singleton<PathManager>.instance.m_pathUnits.m_buffer;
                for (int i = 1; i < vs.Length; i++) {
                    var v = vs[i];
                    if ((v.m_flags & Vehicle.Flags.Spawned) == 0 || v.m_leadingVehicle != 0) continue;
                    if (v.Info == null || (v.Info.m_vehicleType & VehicleInfo.VehicleType.Car) == 0) continue;
                    active++;
                    if (v.m_path == 0 || v.m_pathPositionIndex == 255) continue;
                    PathUnit.Position p;
                    if (!paths[v.m_path].GetPosition(v.m_pathPositionIndex >> 1, out p) || p.m_segment == 0) continue;
                    int speed = Mathf.RoundToInt(v.GetLastFrameVelocity().magnitude * 100f);
                    if (speed < 10) stopped++;
                    tracked++;
                    trace.WriteLine(t + "," + i + "," + p.m_segment + "," + p.m_lane + "," +
                        v.m_lastPathOffset + "," + speed + "," + v.m_sourceBuilding + "," +
                        v.m_targetBuilding + "," + v.m_path);
                }
                uint pop = Singleton<DistrictManager>.instance.m_districts.m_buffer[0].m_populationData.m_finalCount;
                census.WriteLine(t + "," + pop + "," + active + "," + tracked + "," + stopped);
                if (++samples % 64 == 1) {
                    Log("Frame " + t + " cars " + tracked + " stationary " + stopped);
                    census.Flush();
                    trace.Flush();
                }
                if (t >= Duration) {
                    Log("COMPLETE frame " + t);
                    finished = true;
                }
            } catch (Exception ex) { Log("FAILED sample " + ex); finished = true; }
            finally { busy = false; }
        }

        private static void DumpRoads(NetManager net) {
            using (var csv = new StreamWriter(FileAt("lanes.csv"))) {
                csv.WriteLine("segment,lane,from_node,to_node,length_m,prefab");
                for (int i = 1; i < net.m_segments.m_buffer.Length; i++) {
                    var seg = net.m_segments.m_buffer[i];
                    if ((seg.m_flags & NetSegment.Flags.Created) == 0 || seg.Info == null) continue;
                    var lanes = seg.Info.m_lanes;
                    for (int j = 0; j < lanes.Length; j++) {
                        var lane = lanes[j];
                        if ((lane.m_vehicleType & VehicleInfo.VehicleType.Car) == 0 ||
                            (lane.m_laneType & (NetInfo.LaneType.Vehicle | NetInfo.LaneType.TransportVehicle)) == 0) continue;
                        bool reverse = (lane.m_finalDirection & NetInfo.Direction.Backward) != 0;
                        if ((seg.m_flags & NetSegment.Flags.Invert) != 0) reverse = !reverse;
                        csv.WriteLine(i + "," + j + "," + (reverse ? seg.m_endNode : seg.m_startNode) + "," +
                            (reverse ? seg.m_startNode : seg.m_endNode) + "," +
                            seg.m_averageLength.ToString("F2", CultureInfo.InvariantCulture) + "," +
                            seg.Info.name.Replace(',',' '));
                    }
                }
            }
        }
    }
}
