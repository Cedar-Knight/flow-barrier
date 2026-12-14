using System;
using System.IO;
using ColossalFramework;
using ColossalFramework.UI;
using UnityEngine;

namespace TidalBarrier {
    public sealed partial class Host {
        private RoadRun run;
        private CameraController cameraRig;
        private Snapshot s;
        private bool paused,home=true,hide,confirm,quick,truck,entryRule;
        private Demand choice;
        private int pace,lens,waitingFor;
        private float loadedAt;
        private float changedAt;
        private uint observedFrame;
        private bool frozen;
        private bool Changing {get{return waitingFor>0;}}
        private bool Complete {get{return !home&&!Changing&&s.Phase==Step.Complete;}}
        private enum Button { Play, Morning, Evening, Balanced, Camera, Speed, Replay, Hide, Exit, Leave, Drive, Rule }
        private void BeginShow(){
            cameraRig=ToolsModifierControl.cameraController;
            cameraRig.m_freeCamera=true;
            CameraController.m_disableCollision=true;
            cameraRig.m_unlimitedCamera=true;
            cameraRig.DisableFocusEffects();
            foreach(var fx in cameraRig.m_camera.GetComponents<MonoBehaviour>()){
                string kind=fx.GetType().Name.ToLowerInvariant();
                if(kind.Contains("depthoffield") || kind.Contains("tiltshift") || kind.Contains("filmgrain")) fx.enabled=false;
            }
            UIView.Show(false);
            // Keep the lane template intact. Omit its repeated street furniture
            // from this private camera, where it would intersect adjacent lanes.
            var lane=PrefabCollection<NetInfo>.FindLoaded("HighwayRamp");
            if(lane!=null)cameraRig.m_camera.cullingMask &= ~lane.m_propLayers;
            var sim=Singleton<SimulationManager>.instance;
            sim.m_enableDayNight=false;
            run=new RoadRun();
            s=run.View;
            SimulationManager.RegisterSimulationManager(run);
            sim.SelectedSimulationSpeed=3;
            sim.SimulationPaused=false;
            loadedAt=Time.realtimeSinceStartup;
            quick=File.Exists(FileAt("autoplay.txt"));
            if(File.Exists(FileAt("options.txt"))){
                string[] options=File.ReadAllLines(FileAt("options.txt"));
                if(options.Length!=3)throw new Exception("Invalid demo settings");
                choice=options[0]=="Balanced"?Demand.Balanced:options[0]=="Evening"?Demand.Evening:Demand.Morning;
                truck=options[1]=="Truck";entryRule=options[2]=="Entry";
            }
            InitDisplay();
            Log("Display "+Screen.width+"x"+Screen.height+" autoplay="+quick);
        }
        private void StartRound(Demand mode) {
            if(Changing||!run.ReadyForPlay)return;
            choice=mode;
            home=hide=confirm=paused=false;
            waitingFor=s.Round+1;
            quick=false;
            run.Restart(mode,truck,entryRule);
            Log("Request "+mode+" round="+waitingFor);
        }
        private void Press(Button key){
            if(state!=State.Playing)return;
            if(key==Button.Exit) {confirm=!confirm;hide=false;return;}
            if(confirm) {if(key==Button.Leave)Quit();return;}
            if(key==Button.Drive||key==Button.Rule){
                if(!Changing&&(home||Complete)){
                    if(key==Button.Drive)truck=!truck;else entryRule=!entryRule;
                    home=true;
                    Log("Choice drive="+(truck?"Truck":"Spine")+" policy="+(entryRule?"Entry":"Pair"));
                }
                return;
            }
            if(key==Button.Camera&&!home){lens=(lens+1)%3;return;}
            if(key==Button.Hide&&!home&&!Complete){hide=!hide;return;}
            if(Changing)return;
            if(key==Button.Speed){pace=pace==0?1:pace==1?3:0;return;}
            if(key==Button.Morning||key==Button.Evening||key==Button.Balanced){
                var plan=(Demand)((int)key-(int)Button.Morning);
                if(home){choice=plan;return;}
                if(plan!=choice || Complete)StartRound(plan);
                return;
            }
            if(key==Button.Replay) {StartRound(choice);return;}
            if(key==Button.Play){
                if(home||Complete)StartRound(choice);
                else paused=!paused;
            }
        }
        private void Keys(){
            if(Input.GetKeyDown(KeyCode.Escape)){Press(Button.Exit);return;}
            if(confirm){if(Input.GetKeyDown(KeyCode.Return))Press(Button.Leave);return;}
            if(Input.GetKeyDown(KeyCode.Space)||Input.GetKeyDown(KeyCode.P)||Input.GetKeyDown(KeyCode.Return))Press(Button.Play);
            if(Input.GetKeyDown(KeyCode.M))Press(Button.Drive);
            if(Input.GetKeyDown(KeyCode.L))Press(Button.Rule);
            if(Input.GetKeyDown(KeyCode.R))Press(Button.Replay);
            if(Input.GetKeyDown(KeyCode.C)||Input.GetKeyDown(KeyCode.Tab))Press(Button.Camera);
            if(Input.GetKeyDown(KeyCode.V))Press(Button.Speed);
            if(Input.GetKeyDown(KeyCode.H))Press(Button.Hide);
            if(Input.GetKeyDown(KeyCode.Alpha1))Press(Button.Morning);
            if(Input.GetKeyDown(KeyCode.Alpha2))Press(Button.Evening);
            if(Input.GetKeyDown(KeyCode.Alpha3))Press(Button.Balanced);
        }
        private void ShowStep(){
            s=run.View;
            if(s.Issue!=null)throw new Exception(s.Issue);
            if(Changing&&s.Round>=waitingFor)waitingFor=0;
            if(Complete)hide=false;
            if(home&&quick&&run.ReadyForPlay&&!confirm&&Time.realtimeSinceStartup>loadedAt+4)StartRound(choice);
            Keys();
            if(state!=State.Playing)return;
            var sm=Singleton<SimulationManager>.instance;
            // The simulation thread consumes restarts. It must get a frame even
            // when the previous results screen or paused run is still showing.
            bool stop=confirm || (home&&run.ReadyForPlay) || (!Changing&&(paused||Complete));
            if(sm.SimulationPaused!=stop)sm.SimulationPaused=stop;
            WatchClock(sm,stop);
            int speed=Changing?3:pace>0?pace:s.SpeedHint;
            if(sm.SelectedSimulationSpeed!=speed)sm.SelectedSimulationSpeed=speed;
            if(UIView.isVisible)UIView.Show(false);
            FrameDisplay(s);
#if SHOW_TEST
            CheckPlayback();
#endif
        }
        private void WatchClock(SimulationManager sm,bool stop){
            float now=Time.realtimeSinceStartup;
            if(stop||!run.ReadyForPlay||sm.m_currentFrameIndex!=observedFrame){
                changedAt=now;
                observedFrame=sm.m_currentFrameIndex;
                frozen=false;
                return;
            }
            if(now-changedAt<1.5f)return;
            if(!frozen){
                frozen=true;
                Log("Clock held at "+observedFrame+" t="+s.Time+" paused="+sm.SimulationPaused+
                    " forced="+sm.ForcedSimulationPaused+" speed="+sm.FinalSimulationSpeed+
                    " won="+sm.m_metaData.m_scenarioWon+" failed="+sm.m_metaData.m_scenarioFailed);
            }
            // A modal in the stock scenario can hold its clock even after our
            // private HUD replaces the stock UI. Never override a player pause.
            if(sm.ForcedSimulationPaused && !paused && !confirm &&
               sm.m_metaData.m_updateMode==SimulationManager.UpdateMode.NewGameFromScenario &&
               sm.m_metaData.m_CityName=="Tidal Barrier"){
                sm.ForcedSimulationPaused=false;
                Log("Released private scenario clock at "+observedFrame);
            }
            if(now-changedAt>30f)throw new Exception("Scenario clock stopped. Please restart the demo.");
        }
        private void EndShow(){
            if(run!=null)run.Shutdown();
            ReleaseDisplay();
        }
    }
}
