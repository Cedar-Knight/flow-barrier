#if SHOW_TEST
using System;
using System.IO;
using UnityEngine;

namespace TidalBarrier {
    // Test-only driver uses the same handlers as the in-game HUD. There is no
    // playback or screen readback code in the player-facing DLL.
    public sealed partial class Host {
        private int shot,checkNumber,holdFrame;
        private Step old=Step.Setup;
        private float exitAt,startAt,holdSince;
        private bool suite,compare,recording,recorded,movie,injected,fixedCapture;
        private int savedFrames,scoreAt;
        private const int MovieRate=30;
        private readonly int[] targets={230,900,1110,1270,1350,1400,1440,1500,1560,1610,1670,1740,1810,1910,2060,2340,2560,3030,3650,4130,4480,4540,4650,4700,4810,5200};
        private void CheckPlayback(){
            float now=Time.realtimeSinceStartup;
            if(now-loadedAt>(compare?1610f:580f)){Log("TEST TIMEOUT");Quit();return;}
            if(home&&run.ReadyForPlay){
                if(startAt==0) {
                    suite=File.Exists(FileAt("suite.txt"));
                    compare=File.Exists(FileAt("compare.txt"));
                    movie=File.Exists(FileAt("record.txt"));
                    startAt=now+(movie?3:2);
                    if(movie){
                        fixedCapture=File.ReadAllText(FileAt("record.txt")).Trim()=="synchronized";
                        if(fixedCapture)Time.captureFramerate=MovieRate;
                        recording=true;
                        StartCoroutine(RecordGame());
                    }
                    else StartCoroutine(Capture("title"));
                }
                if(fixedCapture?savedFrames>=MovieRate*3:now>startAt)Press(Button.Play);
                return;
            }
            if(s.Phase!=old){old=s.Phase;Log("Phase "+old+" at "+s.Time);}
            if(Changing || s.Round==0)return;
            if(movie){
                if(Complete) {
                    if(exitAt==0){exitAt=now+6;scoreAt=savedFrames;}
                    if(fixedCapture?savedFrames-scoreAt>=MovieRate*6:now>exitAt)recording=false;
                    if(recorded)Quit();
                }
                return;
            }
            if(!compare && s.Round==1 && shot<targets.Length && s.Time>=targets[shot]){
                StartCoroutine(Capture("view-"+shot));
                Log("View "+shot+" t="+s.Time+" pos="+cameraRig.m_camera.transform.position+" dir="+cameraRig.m_camera.transform.eulerAngles);
                shot++;
            }
            if(suite){
                if(s.Round==2&&s.Time>=1450&&checkNumber==0) {
                    Press(Button.Drive);Press(Button.Rule);
                    if(entryRule||truck||home)throw new Exception("Changed mode mid-run");
                    Press(Button.Play);
                    holdSince=now;
                    checkNumber=1;
                }
                if(checkNumber==1&&now>holdSince+.5f){
                    holdFrame=s.Time;
                    StartCoroutine(Capture("paused"));
                    checkNumber=2;
                }
                if(checkNumber==2&&now>holdSince+1.3f){
                    if(!paused||s.Time!=holdFrame)throw new Exception("Pause did not hold");
                    Press(Button.Camera);Press(Button.Hide);
                    if(lens!=1||!hide)throw new Exception("Overview or clean view failed");
                    checkNumber=3;
                }
                if(checkNumber==3&&now>holdSince+2.3f){
                    StartCoroutine(Capture("clean"));
                    checkNumber=4;
                }
                if(checkNumber==4&&now>holdSince+2.8f){
                    Press(Button.Hide);Press(Button.Camera);
                    if(lens!=2||hide)throw new Exception("Close view failed");
                    Press(Button.Exit);
                    if(!confirm)throw new Exception("Confirmation not open");
                    StartCoroutine(Capture("confirm"));
                    checkNumber=5;
                }
                if(checkNumber==5&&now>holdSince+3.7f){
                    Press(Button.Exit);Press(Button.Camera);
                    Press(Button.Speed);Press(Button.Speed);Press(Button.Speed);
                    Press(Button.Play);
                    if(lens!=0||pace!=0||paused||confirm)throw new Exception("Resume failed");
                    checkNumber=6;
                    Log("CHECK pause, camera, clean HUD, exit cancel, pace and resume passed at "+holdFrame);
                }
                if(checkNumber==6 && s.Round==2 && s.Time>=2340){
                    StartCoroutine(Capture("evening")); checkNumber=7;
                }
                if(checkNumber==7 && s.Round==3 && s.Time>=2500){
                    StartCoroutine(Capture("balanced")); checkNumber=8;
                }
                if(checkNumber==8 && s.Round==4 && s.Phase==Step.Transfer && s.Motion>.35f){
                    checkNumber=9;
                    Log("CHECK requesting replay during transfer at "+s.Time);
                    Press(Button.Replay);
                    return;
                }
                if(!injected&&s.Round==5&&s.Time>=790){
                    var sim=ColossalFramework.Singleton<SimulationManager>.instance;
                    if(!sim.ForcedSimulationPaused){
                        sim.ForcedSimulationPaused=true;
                        injected=true;
                        Log("CHECK injected engine pause at "+s.Time);
                    }
                }
            }
            if(Complete){
                if(exitAt==0){
                    exitAt=now+(compare?.63f:2.5f);
                    StartCoroutine(Capture("result-"+s.Round));
                }
                if(now>exitAt){
                    exitAt=0;
                    if(compare){
                        if(s.Round==12){Log("CHECK full 2x2x3 factorial finished");Quit();return;}
                        // Three profiles per mechanism and detector policy.
                        int i=s.Round/3;
                        bool desiredTruck=i==1||i==2,desiredEntry=i>=2;
                        if(truck!=desiredTruck)Press(Button.Drive);
                        if(entryRule!=desiredEntry)Press(Button.Rule);
                        if(entryRule!=desiredEntry||truck!=desiredTruck)throw new Exception("Toggle failed");
                        Press(Button.Morning+s.Round%3);
                        if(home)Press(Button.Play);
                        return;
                    }
                    if(!suite){Quit();return;}
                    if(s.Round==1)Press(Button.Evening);
                    if(s.Round==2)Press(Button.Balanced);
                    if(s.Round==3)Press(Button.Morning);
                    if(s.Round==5){
                        if(checkNumber!=9||!injected)throw new Exception("Missing playback check");
                        Log("CHECK completed suite including a mid-transfer reset");
                        Press(Button.Exit);Press(Button.Leave);
                    }
                }
            }
        }
        // Development output only. The release build contains neither this
        // recorder nor frame readback. Traffic data flows to the screen one way.
        private System.Collections.IEnumerator RecordGame(){
            int fps=fixedCapture?MovieRate:24;
            var end=new WaitForEndOfFrame();
            int width=Screen.width,height=Screen.height,n=0,fresh=0;
            float zero=Time.realtimeSinceStartup;
            var tex=new Texture2D(width,height,TextureFormat.RGB24,false);
            using(var index=new StreamWriter(FileAt("frames.csv")))
            using(var stream=new FileStream(FileAt("frames.rgb"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,1024*1024)){
                index.WriteLine("frame,source_seconds,step,simulation_frame,progress,split,fixed_wait,tidal_wait,fixed_passed,tidal_passed");
                try{
                    while(recording&&state==State.Playing&&n<fps*150){
                        yield return end;
                        float elapsed=Time.realtimeSinceStartup-zero;
                        int target=fixedCapture?n:(int)(elapsed*fps);
                        if(n>target||state!=State.Playing)continue;
                        tex.ReadPixels(new Rect(0,0,width,height),0,0,false);
                        var raw=tex.GetRawTextureData();
                        if(raw.Length!=width*height*3){Log("RECORD invalid pixel count");break;}
                        fresh++;
                        while(n<=target && n<fps*150) {
                            stream.Write(raw,0,raw.Length);
                            index.WriteLine(n+","+elapsed.ToString("F4",Inv)+","+(home?"Title":s.Phase.ToString())+","+
                                s.Time+","+s.Motion.ToString("F4",Inv)+","+s.Split+","+s.Fixed.Waiting+","+s.Tidal.Waiting+
                                ","+s.Fixed.Passed+","+s.Tidal.Passed);
                            n++;
                        }
                        savedFrames=n;
                    }
                }finally{if(fixedCapture)Time.captureFramerate=0;Destroy(tex);}
            }
            Log("RECORD "+width+"x"+height+" frames="+n+" unique="+fresh+" fps="+fps);
            recorded=true;
        }
    }
}
#endif
