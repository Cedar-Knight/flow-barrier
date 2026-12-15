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
        private bool stopped;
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
        partial void StartScene();
        partial void TickScene(SimulationManager sm);
        partial void CloseScene();
        private void StartLab(){
            var opts=File.ReadAllLines(FileAt("lab.txt"));
            Mode=opts[0]; LabSpeed=int.Parse(opts[1]);
            if(city!="Fix the Traffic"||LabSpeed<1||LabSpeed>3)throw new Exception("Invalid city or speed");
            Log("Lab "+Mode+" speed="+LabSpeed+" UTC "+DateTime.UtcNow.ToString("o"));
            StartScene();
        }
        private void UpdateLab(SimulationManager sm){
            if(sm.SimulationPaused)sm.SimulationPaused=false;
            TickScene(sm);
        }
        private bool FinishLab(){return true;}
        private void StopLab(){
            if(stopped)return; stopped=true;
            Quiet();
            File.WriteAllText(FileAt("quiet-end.txt"),"checks,resets,failed,paused,volume,mixer_checks\n"+audioFrames+","+audioResets+","+
                audioBad+","+(AudioListener.pause?1:0)+","+AudioListener.volume.ToString("R",System.Globalization.CultureInfo.InvariantCulture)+","+mixerFrames+"\n");
            CloseScene();
        }
    }

    internal sealed partial class Export {
        private long begin,entry,accum,maximum;
        private int calls;
        private StreamWriter timing;
        partial void SetupSite();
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
