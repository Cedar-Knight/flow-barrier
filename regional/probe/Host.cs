// Passive game data export. Based on study/game/TidalStudy.cs.
// Only a newly loaded stock scenario in our dedicated process is eligible.
using System;
using System.IO;
using ColossalFramework;
using ColossalFramework.Packaging;
using ColossalFramework.UI;
using UnityEngine;
using ICities;

namespace TidalProbe {
    public sealed class Probe : IUserMod {
        public string Name { get { return "Tidal / Read-only road survey"; } }
        public string Description { get { return "Only active in the local survey launcher."; } }
        public Probe() {
            var root=Environment.GetEnvironmentVariable("TIDAL_OBSERVER");
            if(Host.Root!=null||string.IsNullOrEmpty(root)||!Path.IsPathRooted(root)||
                !File.Exists(Path.Combine(root,"survey.txt"))||File.Exists(Path.Combine(root,"survey.log"))) return;
            Host.Root=root;
            var go=new GameObject("Tidal / network observer");
            UnityEngine.Object.DontDestroyOnLoad(go);
            go.AddComponent<Host>();
        }
    }

    public sealed class Host : MonoBehaviour {
        public static string Root;
        internal static string FileAt(string p){return Path.Combine(Root,p);}
        internal static void Log(string m){
            lock(typeof(Host)){File.AppendAllText(FileAt("survey.log"),DateTime.UtcNow.ToString("s")+" "+m+"\n");}
        }
        private int stage;
        private float start,poll;
        private string city;
        private int duration;
        private Export worker;
        internal const string Name="Tidal read-only survey";
        private void Start(){
            start=Time.realtimeSinceStartup;
            Application.runInBackground=true;
            Log("Game "+BuildConfig.applicationVersionFull);
        }
        private void Begin() {
            if(UnityEngine.SceneManagement.SceneManager.GetActiveScene().name!="IntroScreen")throw new Exception("Main menu required");
            string[] args=File.ReadAllLines(FileAt("survey.txt"));
            city=args[0]; duration=int.Parse(args[1]);
            if(duration<512||duration>32768||duration%8!=0)throw new Exception("Duration invalid");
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
                if(worker!=null&&worker.Finished){End();return;}
                if(now>poll){
                    poll=now+0.5f;
                    if(now-start>1000f||File.Exists(FileAt("stop.txt"))){Log("INTERRUPTED");End();return;}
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
                    worker=new Export(duration);
                    SimulationManager.RegisterSimulationManager(worker);
                    stage=2;
                    sm.SelectedSimulationSpeed=3;
                }
                if(sm.SimulationPaused)sm.SimulationPaused=false;
            }catch(Exception e){Log("ERROR "+e);End();}
        }
        private void End(){
            if(stage<0)return;
            stage=-1;
            if(worker!=null)worker.Stop();
            Log("Exit dedicated survey");
            Application.Quit();
        }
        private void OnApplicationQuit(){if(worker!=null)worker.Stop();}
    }
}
