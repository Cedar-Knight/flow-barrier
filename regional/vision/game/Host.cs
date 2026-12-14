// Offscreen training cameras. Stock scenario bootstrap adapted from regional/probe/Host.cs.
// Only a newly loaded stock scenario in our dedicated process is eligible.
using System;
using System.IO;
using ColossalFramework;
using ColossalFramework.Packaging;
using ColossalFramework.UI;
using UnityEngine;
using ICities;

namespace TidalOptics {
    public sealed class Optics : IUserMod {
        public string Name { get { return "Tidal / Median camera"; } }
        public string Description { get { return "Only active in the local survey launcher."; } }
        public Optics() {
            var root=Environment.GetEnvironmentVariable("TIDAL_OPTICS");
            if(Host.Root!=null||string.IsNullOrEmpty(root)||!Path.IsPathRooted(root)||
                !File.Exists(Path.Combine(root,"batch.txt"))||File.Exists(Path.Combine(root,"capture.log"))) return;
            Host.Root=root;
            var go=new GameObject("Tidal / camera coordinator");
            UnityEngine.Object.DontDestroyOnLoad(go);
            go.AddComponent<Host>();
        }
    }

    public sealed class Host : MonoBehaviour {
        public static string Root;
        internal static string FileAt(string p){return Path.Combine(Root,p);}
        internal static void Log(string m){
            lock(typeof(Host)){File.AppendAllText(FileAt("capture.log"),DateTime.UtcNow.ToString("s")+" "+m+"\n");}
        }
        private int stage;
        private float start,poll;
        private string city;
        private int duration;
        private Station worker;
        private CameraController rig;
        private int index,settle;
        private string[] rows;
        private View spec;
        private volatile bool applied;
        private void SetScene(){
            var sm=Singleton<SimulationManager>.instance;
            if(sm.m_metaData.m_CityName!=Name)return;
            uint hour=(uint)(spec.Hour*SimulationManager.DAYTIME_HOUR_TO_FRAME);
            sm.m_enableDayNight=true;
            sm.m_dayTimeOffsetFrames=(hour-sm.m_currentFrameIndex)&(SimulationManager.DAYTIME_FRAMES-1);
            var weather=Singleton<WeatherManager>.instance;
            weather.m_enableWeather=true;
            weather.m_targetRain=weather.m_currentRain=spec.Rain;
            weather.m_targetCloud=weather.m_currentCloud=Math.Min(1,.06f+spec.Rain);
            weather.m_targetFog=weather.m_currentFog=spec.Fog;
            weather.m_groundWetness=spec.Rain;
            applied=true;
        }
        internal const string Name="Tidal camera study";
        private void Start(){
            start=Time.realtimeSinceStartup;
            Application.runInBackground=true;
            Log("Game "+BuildConfig.applicationVersionFull);
        }
        private void Begin() {
            if(UnityEngine.SceneManagement.SceneManager.GetActiveScene().name!="IntroScreen")throw new Exception("Main menu required");
            string[] args=File.ReadAllLines(FileAt("batch.txt"));
            city=args[0];duration=args.Length-1;rows=args;
            if(duration<1||duration>32)throw new Exception("Batch size");
            foreach(var dlc in new[]{SteamHelper.DLC.InMotionDLC,SteamHelper.DLC.NaturalDisastersDLC,
                                      SteamHelper.DLC.GreenCitiesDLC,SteamHelper.DLC.ModderPack23})
                Log("Expansion "+dlc+" available="+SteamHelper.IsDLCAvailable(dlc));
            SteamHelper.DLC required;
            switch(city){
                case "Fix the Traffic":case "Trains":case "Ferry Empire":required=SteamHelper.DLC.InMotionDLC;break;
                case "Green Power":case "City of Gardens":case "Clean Up Crew":required=SteamHelper.DLC.GreenCitiesDLC;break;
                case "Alpine Villages":case "Island Hopping":case "Tornado Country":case "By The Dam":
                case "Floodland":required=SteamHelper.DLC.NaturalDisastersDLC;break;
                default:throw new Exception("Unsupported scenario");
            }
            if(!SteamHelper.IsDLCAvailable(required))throw new Exception("Unavailable expansion "+required);
            ScenarioMetaData match=null;
            string id=null;
            foreach(var asset in PackageManager.FilterAssets(UserAssetType.ScenarioMetaData)){
                var file=Path.GetFileNameWithoutExtension(asset.package.packagePath);
                var meta=asset.Instantiate<ScenarioMetaData>();
                if(!meta.getBuiltin)continue;
                Log("Catalog "+file+" environment="+meta.getEnvironment+" invert="+meta.invertTraffic+" population="+meta.getPopulation);
                if(!string.Equals(file,city,StringComparison.OrdinalIgnoreCase))continue;
                match=meta; id=asset.fullName;
            }
            if(match==null)throw new Exception("No built-in city "+city);
            var r=new SimulationMetaData();
            r.m_updateMode=SimulationManager.UpdateMode.NewGameFromScenario;
            r.m_environment=match.getEnvironment;
            r.m_CityName=Name;
            r.m_ScenarioAsset=id;
            r.m_ScenarioName=match.scenarioName;
            r.m_disableAchievements=SimulationMetaData.MetaBool.True;
            r.m_invertTraffic=match.invertTraffic ? SimulationMetaData.MetaBool.True:SimulationMetaData.MetaBool.False;
            Log("Loading "+id);
            stage=1;
            Singleton<LoadingManager>.instance.LoadLevel(match.assetRef,"Game","InGame",r,false);
        }
        private void Update(){
            if(stage<0)return;
            try{
                float now=Time.realtimeSinceStartup;
                if(worker!=null&&worker.Error!=null)throw new Exception(worker.Error);
                if(now>poll){
                    poll=now+0.5f;
                    if(now-start>4800f||File.Exists(FileAt("stop.txt"))){Log("INTERRUPTED");End();return;}
                }
                if(!Singleton<LoadingManager>.exists)return;
                var loader=Singleton<LoadingManager>.instance;
                if(loader.m_currentlyLoading)return;
                if(stage==0){if(now-start>=12&&UIView.GetAView()!=null)Begin();return;}
                if(!loader.m_loadingComplete||!Singleton<SimulationManager>.exists)return;
                var sm=Singleton<SimulationManager>.instance;
                if(sm.m_metaData==null||sm.m_metaData.m_updateMode!=SimulationManager.UpdateMode.NewGameFromScenario||
                   sm.m_metaData.m_CityName!=Name)throw new Exception("No dedicated scenario");
                if(stage==1){
                    if(loader.autoSaveTimer!=null)loader.autoSaveTimer.Stop();
                    Log("Loaded frame="+sm.m_currentFrameIndex+" duration="+duration);
                    rig=ToolsModifierControl.cameraController;
                    if(rig==null||Camera.main==null)return;
                    rig.m_freeCamera=true;rig.m_unlimitedCamera=true;
                    rig.DisableFocusEffects();
                    sm.SelectedSimulationSpeed=1;
                    stage=2;
                }
                if(sm.SimulationPaused)sm.SimulationPaused=false;
                if(stage==2){
                    if(++index>duration){Log("COMPLETE sessions="+duration);End();return;}
                    spec=new View(rows[index]);
                    var link=Singleton<NetManager>.instance.m_segments.m_buffer[spec.Segment];
                    if((link.m_flags&NetSegment.Flags.Created)==0||link.Info==null||
                        Vector3.Distance(link.m_middlePosition,spec.Start)>170f)throw new Exception("Wrong segment");
                    Log("Station "+index+" "+spec.Key+" id="+spec.Segment+" "+link.Info.name);
                    // The overhead view keeps the scene graph resident. Sensor geometry is
                    // world-fixed and never derived from this camera or a screen capture.
                    rig.SetOverrideModeOn(spec.Start+spec.Along*32f,new Vector2(0,69),115);
                    applied=false;
                    sm.AddAction(SetScene);
                    settle=Time.frameCount+85;
                    stage=3;
                }
                if(stage==3&&applied&&Time.frameCount>=settle){
                    var named=new GameObject("Tidal / median "+spec.Key);
                    worker=named.AddComponent<Station>();
                    worker.Setup(spec,rig.m_camera);
                    stage=4;
                    Log("Capture "+spec.Key+" reference="+sm.m_referenceFrameIndex);
                }else if(stage==4&&worker.Finished){
                    worker.Stop();
                    Destroy(worker.gameObject);
                    worker=null;
                    Log("Recorded "+spec.Key+" count="+spec.Count);
                    stage=2;
                }
            }catch(Exception e){Log("ERROR "+e);End();}
        }
        private void End(){
            if(stage<0)return;
            stage=-1;
            if(worker!=null)worker.Stop();
            Log("Exit dedicated study");
            Application.Quit();
        }
        private void OnApplicationQuit(){if(worker!=null)worker.Stop();}
    }
}
