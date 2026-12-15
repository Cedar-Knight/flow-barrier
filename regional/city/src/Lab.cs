using System;
using System.IO;
using System.Diagnostics;
using ColossalFramework;
using UnityEngine;

namespace TidalCity {
    public sealed partial class Host {
        internal static string Mode;
        internal static int LabSpeed;
        internal static volatile int Clock=-1;
#if CITY_FILM
        // A long-held service route can clear late. Leave time to observe
        // native traffic in the original direction after restoration.
        private const float LabLimit=4400f;
        private const int LabMaxTicks=61440;
#elif CITY_EXTENDED
        private const float LabLimit=1780f;
#if CITY_RGB
        private const int LabMaxTicks=32768;
#else
        private const int LabMaxTicks=61440;
#endif
#else
        private const float LabLimit=1000f;
        private const int LabMaxTicks=32768;
#endif
        private bool stopped;
        partial void StartScene();
        partial void TickScene(SimulationManager sm);
        partial void CloseScene();
#if CITY_WATCH
        // Built only for the user-opened read-only viewer. Leave the mixer,
        // listener and the Windows audio session completely untouched.
        internal static void ConfirmAudio(string phase){
            if(File.ReadAllLines(FileAt("lab.txt"))[0]!="View"||File.ReadAllText(FileAt("capture.txt")).Trim()!="Watch")
                throw new Exception("Player is restricted to a user-opened replay");
        }
#else
        private int audioFrames,audioResets,audioBad,mixerFrames;
        private void Awake(){Quiet();}
        private void LateUpdate(){Quiet();}
        private void Quiet(){
            if(Root==null)return;
            if(Singleton<AudioManager>.exists){
                var mixer=Singleton<AudioManager>.instance;
                // Runtime-only mute flags. Do not touch saved user volume settings.
                mixer.MuteAll=true;
                mixer.MuteRadio=true;
                // This dedicated, muted process never consumes the audio mix.
                // Keep the legacy game's per-render sound callback parked,
                // including when a camera is rotated away from the main view.
                if(Mode!=null&&mixer.enabled)mixer.enabled=false;
                mixerFrames++;
                if(!mixer.MuteAll||!mixer.MuteRadio)audioBad++;
            }
            if(!AudioListener.pause||AudioListener.volume!=0f){
                AudioListener.volume=0f;
                AudioListener.pause=true;
                audioResets++;
            }
            audioFrames++;
            if(!AudioListener.pause||AudioListener.volume!=0f)audioBad++;
        }
        internal static void ConfirmAudio(string phase){
            var path=FileAt("audio-ok.txt");
            var written=File.GetLastWriteTimeUtc(path);
            var age=(DateTime.UtcNow-written).TotalSeconds;
            using(var p=Process.GetCurrentProcess()){
                if(!File.Exists(path)||age<0||age>4||File.ReadAllText(path)!=p.Id.ToString())
                    throw new Exception("Unconfirmed game audio at "+phase);
            }
            Log("Session mute confirmed "+phase+" age_ms="+(int)(age*1000));
        }
#endif
        private void StartLab(){
            ConfirmAudio("start");
            var opts=File.ReadAllLines(FileAt("lab.txt"));
            Mode=opts[0]; LabSpeed=int.Parse(opts[1]);
            if(city!="Fix the Traffic"||LabSpeed<1||LabSpeed>3)throw new Exception("Invalid city or speed");
            Log("Lab "+Mode+" speed="+LabSpeed+" UTC "+DateTime.UtcNow.ToString("o"));
            StartScene();
        }
        private void UpdateLab(SimulationManager sm){
            Progress(sm);
            if(sm.SimulationPaused)sm.SimulationPaused=false;
            TickScene(sm);
        }
        private uint progressFrame;
        private float progressTime,notice;
        private bool milestoneHandled;
        private void Progress(SimulationManager sm){
            float now=Time.realtimeSinceStartup;
            if(sm.m_currentFrameIndex!=progressFrame){
                progressTime=now;progressFrame=sm.m_currentFrameIndex;notice=0;milestoneHandled=false;
            }else if(!milestoneHandled&&now-progressTime>=1.5f&&sm.ForcedSimulationPaused&&
                     Clock>=0&&sm.m_metaData.m_CityName==Name&&(Mode=="Street"||Mode=="Camera")&&
                     ColossalFramework.UI.UIView.GetModalComponent()!=null&&
                     ColossalFramework.UI.UIView.GetModalComponent().name=="UnlockingPanel"){
                // Only the game's own milestone notice in this disposable
                // scene. Never pop an arbitrary modal or clear forced pause.
                var modal=ColossalFramework.UI.UIView.GetModalComponent();
                var milestone=modal.GetComponent<UnlockingPanel>();
                milestoneHandled=true;
                if(milestone!=null&&milestone.isVisible){
                    Log("Milestone notice tick="+Clock+" population="+milestone.population+" closing");
                    milestone.Hide();
                }else Log("Milestone notice unrecognised tick="+Clock);
            }else if(now-progressTime>=12&&now-notice>=12){
                notice=now;
                var modal=ColossalFramework.UI.UIView.GetModalComponent();
                Log("Progress check tick="+Clock+" paused="+sm.SimulationPaused+" forced="+sm.ForcedSimulationPaused+
                    " speed="+sm.FinalSimulationSpeed+" modal="+(modal==null?"none":modal.name));
                if(now-progressTime>=70)throw new Exception("No simulation progress for 70 seconds");
            }
        }
        private float settling;
        private uint stoppedAt;
        private bool FinishLab(){
            var sm=Singleton<SimulationManager>.instance;
            if(!sm.SimulationPaused)sm.SimulationPaused=true;
            // Let simulation callbacks and path workers drain before the game's
            // own teardown unloads TM:PE. Keep all teardown diagnostics.
            float now=Time.realtimeSinceStartup;
            if(settling==0||stoppedAt!=sm.m_currentFrameIndex){
                stoppedAt=sm.m_currentFrameIndex;settling=now;
            }
            if(now-settling<.45f&&now-start<990f)return false;
#if CITY_VIEW
#if !CITY_WATCH
            if(now-start>990f)throw new Exception("Replay timeout");
#endif
            if(!Playback())return false;
#endif
            Singleton<PathManager>.instance.WaitForAllPaths();
            return true;
        }
        private void StopLab(){
            if(stopped)return; stopped=true;
#if !CITY_WATCH
            Quiet();
            File.WriteAllText(FileAt("quiet-end.txt"),"checks,resets,failed,paused,volume,mixer_checks\n"+audioFrames+","+audioResets+","+
                audioBad+","+(AudioListener.pause?1:0)+","+AudioListener.volume.ToString("R",System.Globalization.CultureInfo.InvariantCulture)+","+mixerFrames+"\n");
#endif
            CloseScene();
        }
    }

    internal sealed partial class Export {
        private long begin,entry,accum,maximum;
        private int calls;
        private StreamWriter timing;
        partial void SetupSite();
        partial void PrimeConditions();
        partial void SetConditions();
        partial void SampleSite();
        partial void StopSite();
        private bool Measure(uint now){
            entry=Stopwatch.GetTimestamp();
            if(tick==0){
                begin=entry;
                timing=Open("cost");
                timing.WriteLine("tick,game_frame,game_time,day_frame,night,rain,fog,cloud,wall_ms,prior_calls,observer_ms,max_ms");
                SetupSite();
            }
            Host.Clock=tick;
            SetConditions();
            if(tick%256==0||tick==duration){
                var sm=Singleton<SimulationManager>.instance;
                var w=Singleton<WeatherManager>.instance;
                double ms=1000d/Stopwatch.Frequency;
                timing.WriteLine(tick+","+now+","+sm.m_currentGameTime.ToString("yyyy-MM-ddTHH:mm:ss",Inv)+","+
                    sm.m_dayTimeFrame+","+(sm.m_isNightTime?1:0)+","+F(w.m_currentRain)+","+F(w.m_currentFog)+","+
                    F(w.m_currentCloud)+","+((entry-begin)*ms).ToString("F4",Inv)+","+calls+","+
                    (accum*ms).ToString("F4",Inv)+","+(maximum*ms).ToString("F4",Inv));
                calls=0;accum=maximum=0;
                timing.Flush();
            }
            SampleSite();
            if(Host.Mode=="Clock"){
                if(tick==duration){
                    Host.Log("COMPLETE tick="+tick+" clock only");
                    Stop();
                }
                return false;
            }
            return true;
        }
        private void RecordCost(){
            if(entry==0)return;
            long spent=Stopwatch.GetTimestamp()-entry;
            accum+=spent;maximum=Math.Max(maximum,spent);calls++;entry=0;
        }
        private void CloseLab(){
            if(timing!=null){timing.Dispose();timing=null;StopSite();}
        }
    }
}
