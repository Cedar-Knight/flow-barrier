// This mod only arms itself in a dedicated Cities: Skylines 1 instance.
// Scenario bootstrap adapted from study/game/TidalStudy.cs. Runs no code on a loaded save.
using System;
using System.IO;
using System.Collections;
using System.Globalization;
using ICities;
using ColossalFramework;
using ColossalFramework.Packaging;
using ColossalFramework.UI;
using UnityEngine;

namespace TidalBarrier {
    public sealed partial class TidalMod : IUserMod {
        public string Name { get {return "Tidal 2 / 自主移栏";} }
        public string Description {get{return "从主菜单的选项或专用启动器进入潮汐车道演示。Reversible lane demonstration.";} }
        public TidalMod() {
            if (Host.Armed) return;
            string folder=Environment.GetEnvironmentVariable("TIDAL_BARRIER");
            if (String.IsNullOrEmpty(folder) || !Path.IsPathRooted(folder)) return;
            string key=Path.Combine(folder,"launch.txt");
            if (!File.Exists(key) || File.ReadAllText(key).Trim()!="TidalBarrier.v2" ||
                File.Exists(Path.Combine(folder,"session.log"))) return;
#if SHOW_TEST
            if(File.Exists(Path.Combine(folder,"test-menu.txt"))){MenuSmoke.Prepare(folder);return;}
#endif
            Activate(folder,false);
        }
        internal static void Activate(string folder,bool menu){
            if(Host.Armed)return;
            Host.Armed=true;
            Host.FromMenu=menu;
            Host.Folder=folder;
            Host.Log("TidalBarrier "+BuildConfig.applicationVersionFull+" fromMenu="+menu);
            var go=new GameObject("Tidal 2 / articulated barrier");
            UnityEngine.Object.DontDestroyOnLoad(go);
            go.AddComponent<Host>();
        }
    }

    public sealed partial class Host : MonoBehaviour {
        internal static bool Armed,FromMenu;
        internal static string Folder;
        internal static string FileAt(string name) { return Path.Combine(Folder,name); }
        internal static void Log(string text) {
            lock(typeof(Host)) {
                File.AppendAllText(FileAt("session.log"),DateTime.UtcNow.ToString("s")+" "+text+"\n");
            }
        }
        internal static readonly CultureInfo Inv=CultureInfo.InvariantCulture;
        private enum State { Menu,Loading,Playing,Error,Closing }
        private State state;
        private string failure;
        private float started, nextPoll;
        private int stable;
        private bool attached;
        private void Start() {
            started=Time.realtimeSinceStartup;
            Application.runInBackground=true;
            Log("Waiting for main menu");
        }
        private void Update() {
            if(state==State.Closing) return;
            try {
                float now=Time.realtimeSinceStartup;
                if(now>=nextPoll) {
                    nextPoll=now+0.5f;
                    if(File.Exists(FileAt("stop.txt"))) { Quit(); return; }
                }
                if(state==State.Error) {if(Input.GetKeyDown(KeyCode.Escape)) Quit(); return;}
                if(state==State.Playing) {
                    if(!Singleton<LoadingManager>.exists || Singleton<LoadingManager>.instance.m_currentlyLoading ||
                       Singleton<LoadingManager>.instance.m_applicationQuitting) {Detach(); return;}
                    ShowStep();
                    return;
                }
                if(now-started>360f) throw new Exception("Loading timed out");
                if(!Singleton<LoadingManager>.exists || Singleton<LoadingManager>.instance.m_currentlyLoading) {stable=0;return;}
                var loader=Singleton<LoadingManager>.instance;
                if(state==State.Menu) {
                    if(now-started<(FromMenu?1f:10f) || UIView.GetAView()==null || ++stable<30) return;
                    string scene=UnityEngine.SceneManagement.SceneManager.GetActiveScene().name;
                    Log("Bootstrap scene "+scene);
                    if(scene!="IntroScreen")
                        throw new Exception("Already in game. No city was touched.");
                    Boot(loader);
                    return;
                }
                if(!loader.m_loadingComplete || !Singleton<SimulationManager>.exists || !Singleton<ToolManager>.exists) return;
                var sm=Singleton<SimulationManager>.instance;
                if(sm.m_metaData==null || sm.m_metaData.m_updateMode!=SimulationManager.UpdateMode.NewGameFromScenario ||
                    sm.m_metaData.m_CityName!="Tidal Barrier") throw new Exception("Wrong scenario. Demo cancelled.");
                if(ToolsModifierControl.cameraController==null || Camera.main==null) return;
                if(loader.autoSaveTimer!=null) loader.autoSaveTimer.Stop();
                Log("Loaded "+sm.m_metaData.m_CityName+" "+sm.m_metaData.m_updateMode+" at "+sm.m_currentFrameIndex);
                attached=true;
                BeginShow();
                state=State.Playing;
            } catch(Exception e) {Fail(e);}
        }
        private void Boot(LoadingManager loader) {
            if(!SteamHelper.IsDLCAvailable(SteamHelper.DLC.InMotionDLC)) throw new Exception("Mass Transit DLC is required.");
            foreach (var asset in PackageManager.FilterAssets(UserAssetType.ScenarioMetaData)) {
                if(!String.Equals(Path.GetFileName(asset.package.packagePath),"Fix the Traffic.crp",StringComparison.OrdinalIgnoreCase)) continue;
                var meta=asset.Instantiate<ScenarioMetaData>();
                if(!meta.getBuiltin || meta.invertTraffic) throw new InvalidOperationException("Unexpected scenario");
                var request=new SimulationMetaData();
                request.m_updateMode=SimulationManager.UpdateMode.NewGameFromScenario;
                request.m_environment=meta.getEnvironment;
                request.m_CityName="Tidal Barrier";
                request.m_ScenarioAsset=asset.fullName;
                request.m_ScenarioName=meta.scenarioName;
                request.m_disableAchievements=SimulationMetaData.MetaBool.True;
                request.m_invertTraffic=SimulationMetaData.MetaBool.False;
                state=State.Loading;
                Log("Loading built-in "+asset.fullName);
                loader.LoadLevel(meta.assetRef,"Game","InGame",request,false);
                return;
            }
            throw new Exception("Fix the Traffic scenario is missing");
        }
        private void Fail(Exception e) {
            if(state==State.Error || state==State.Closing) return;
            state=State.Error;
            failure=e.Message;
            Log("ERROR "+e);
            if(attached && Singleton<SimulationManager>.exists) Singleton<SimulationManager>.instance.SimulationPaused=true;
        }
        private void OnGUI() {
            if(state==State.Error) {
                GUI.depth=-2000;
                GUI.Box(new Rect(Screen.width/2-300,Screen.height/2-76,600,152),
                  "Tidal / Demo stopped\n\n"+failure+"\nSee session.log in the demo run folder.");
                if(GUI.Button(new Rect(Screen.width/2-95,Screen.height/2+22,190,34),"Exit demo   Esc")) Quit();
                return;
            }
            try {DrawScreen();}catch(Exception ex){Fail(ex);}
        }
        private void Detach() {
            state=State.Closing;
            if(!attached)return;
            attached=false;
            EndShow();
            Log("Detached");
        }
        private void Quit() {
            if(state==State.Closing)return;
            Detach();
            Log("Exit dedicated session");
            Application.Quit();
        }
        private void OnApplicationQuit(){Detach();}
        private void OnDestroy(){Detach();}
#if SHOW_TEST || SURVEY
        internal IEnumerator Capture(string name) {
            yield return new WaitForEndOfFrame();
            if(state!=State.Playing) yield break;
            var tex=new Texture2D(Screen.width,Screen.height,TextureFormat.RGB24,false);
            try{
                tex.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0,false);
                tex.Apply(false);
                File.WriteAllBytes(FileAt(name+".png"),tex.EncodeToPNG());
            } finally {Destroy(tex);}
        }
#endif
    }
}
