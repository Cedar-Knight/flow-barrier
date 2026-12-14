#if SHOW_TEST
using System;
using System.IO;
using UnityEngine;

namespace TidalSight {
    // QA only. Use the same profile, lens toggle, replay and pause handlers
    // available to the player. Screen recording is a one-way output.
    public sealed partial class Host {
        private string[] lineup;
        private int testCase,shot,firstNotice,holdFrame;
        private Step lastPhase=Step.Setup;
        private float exitAt,startAt,holdAt;
        private bool recording,recorded,movie,fixedCapture,qa,stoppedOnce;
        private int savedFrames,scoreAt,stepQA;
        private const int MovieRate=30;
        private readonly int[] targets={180,560,825,990,1120,1270,1380,1510,1640,1750,1940,2200,2900,3410,3800,4350,4830,5290};
        private void CheckPlayback(){
            float now=Time.realtimeSinceStartup;
            if(now-loadedAt>2300f){Log("TEST TIMEOUT");Quit();return;}
            if(home&&run.ReadyForPlay&&optics.Ready){
                if(startAt==0){
                    lineup=File.ReadAllLines(FileAt("lineup.txt"));
                    if(lineup.Length==0||lineup.Length>12)throw new Exception("QA count");
                    movie=File.Exists(FileAt("record.txt"));
                    qa=File.Exists(FileAt("exercise.txt"));
                    startAt=now+2f;
                    if(movie){
                        fixedCapture=true;Time.captureFramerate=MovieRate;
                        recording=true;StartCoroutine(RecordGame());
                    }else StartCoroutine(Capture("title"));
                }
                if(movie?savedFrames>=3*MovieRate:now>=startAt)Press(Button.Play);
                return;
            }
            if(s.Phase!=lastPhase){
                lastPhase=s.Phase;Log("Phase "+lastPhase+" at "+s.Time+" round "+s.Round);
                if(!movie&&!Changing&&s.Round>0)StartCoroutine(Capture("phase-"+s.Round+"-"+s.Switches+"-"+s.Phase));
            }
            if(home||Changing||s.Round==0)return;
            if(movie){
#if !COUNT_REFERENCE
                // Show the actual live sensor at a larger size, through the
                // same HUD action as Z. Never obscure a divider transfer.
                bool focus=s.Phase==Step.Open&&(choice==Demand.Morning?
                    s.Time>=608&&s.Time<1060:s.Time>=2240&&s.Time<2700);
                if(!Complete&&focus!=large){Enlarge();Log("Film zoom "+large+" at "+s.Time);}
#endif
                if(Complete){
                    if(exitAt==0){exitAt=now+6;scoreAt=savedFrames;}
                    if(savedFrames-scoreAt>=MovieRate*6)recording=false;
                    if(recorded)Quit();
                }
                return;
            }
            if(shot<targets.Length&&s.Time>=targets[shot]){
                if(s.Round==1||shot==2||shot==5||shot==9)
                    StartCoroutine(Capture("view-"+s.Round+"-"+shot));
                shot++;
            }
            if(s.Time>=firstNotice+256){
                firstNotice=s.Time;
                Log("CAM round="+s.Round+" t="+s.Time+" seen="+s.Seen+" W="+s.WestIn+"/"+s.WestOut+
                    " E="+s.EastIn+"/"+s.EastOut+" count="+s.Switches);
            }
            if(qa&&s.Round==1&&s.Time>630){
                if(stepQA==0){
                    bool before=singleCamera;Press(Button.Rule);
                    if(singleCamera!=before||home)throw new Exception("Lens change while running");
                    Press(Button.Play);
                    holdAt=now;stepQA=1;
                }
                if(stepQA==1&&now>holdAt+.5f){
                    holdFrame=s.Time;Enlarge();
                    if(!large||!picture)throw new Exception("Camera zoom");
                    StartCoroutine(Capture("pause"));stepQA=2;
                }
                if(stepQA==2&&now>holdAt+1.3f){
                    if(!paused||s.Time!=holdFrame)throw new Exception("Pause");
                    Enlarge();if(large)throw new Exception("Camera shrink");
                    Press(Button.Camera);Press(Button.Hide);
                    if(lens!=1||!hide)throw new Exception("Camera toggle");
                    stepQA=3;
                }
                if(stepQA==3&&now>holdAt+1.9f){
                    StartCoroutine(Capture("clean"));stepQA=4;
                }
                if(stepQA==4&&now>holdAt+2.3f){
                    Press(Button.Hide);Press(Button.Camera);
                    Press(Button.Drive);if(picture)throw new Exception("Panel");
                    Press(Button.Drive);if(!picture)throw new Exception("Panel reopen");
                    Press(Button.Exit);if(!confirm)throw new Exception("Ask before leaving");
                    StartCoroutine(Capture("confirm"));stepQA=5;
                }
                if(stepQA==5&&now>holdAt+3.1f){
                    Press(Button.Exit);Press(Button.Camera);
                    Press(Button.Speed);
                    if(pace!=2)throw new Exception("Speed toggle");
                    Press(Button.Speed);
                    Press(Button.Play);
                    if(paused||confirm||pace!=0||lens!=0)throw new Exception("Resume");
                    stepQA=6;Log("CHECK pause, panel, zoom, clean, camera, exit cancel and resume");
                }
            }
            if(qa&&!stoppedOnce&&s.Round==1&&s.Phase==Step.Transfer&&s.Motion>=.33f){
                stoppedOnce=true;Press(Button.Replay);
                Log("CHECK replay in motion");return;
            }
            if(Complete){
                if(exitAt==0){
                    exitAt=now+1.45f;
                    StartCoroutine(Capture("result-"+s.Round));
                    Log("TEST finished "+testCase+" total="+(lineup==null?-1:lineup.Length));
                }else if(now>exitAt){
                    exitAt=0;shot=0;firstNotice=0;
                    if(++testCase>=lineup.Length){
                        if(qa&&(!stoppedOnce||stepQA!=6))throw new Exception("Incomplete UI checks");
                        Press(Button.Exit);Press(Button.Leave);return;
                    }
                    string[] spec=lineup[testCase].Split(',');
                    bool one=spec[1]=="1";
                    if(singleCamera!=one)Press(Button.Rule);
                    if(singleCamera!=one)throw new Exception("Lens choice");
                    Press(spec[0]=="Evening"?Button.Evening:spec[0]=="Balanced"?Button.Balanced:Button.Morning);
                    if(home)Press(Button.Play);
                }
            }
        }
        private string RecordedLens(){
#if !COUNT_REFERENCE
            var v=shown;
            if(!home&&!Changing&&!Complete&&picture&&!hide&&v!=null&&v.Round==s.Round){
                var q=v.Total;
                return ","+v.Site+","+v.Index+","+q.At.ToString("R",Inv)+","+v.Offset.ToString("R",Inv)+","+
                    (large?1:0)+","+q.Crossed(0)+","+q.Crossed(1)+","+(s.Seen?1:0)+","+s.WestIn+","+s.WestOut;
            }
#endif
            return ",,,,,,,,,,";
        }
        private System.Collections.IEnumerator RecordGame(){
            int fps=fixedCapture?MovieRate:24;
            var end=new WaitForEndOfFrame();
            int width=Screen.width,height=Screen.height,n=0,fresh=0;
            float zero=Time.realtimeSinceStartup;
            var tex=new Texture2D(width,height,TextureFormat.RGB24,false);
            using(var index=new StreamWriter(FileAt("frames.csv")))
            using(var stream=new FileStream(FileAt("frames.rgb"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,1024*1024)){
                index.WriteLine("frame,source_seconds,step,simulation_frame,progress,split,fixed_wait,tidal_wait,fixed_passed,tidal_passed,site,lens_frame,lens_t,offset,zoom,pairs_f,pairs_b,vote_ok,vote_f,vote_b");
                try{
                    while(recording&&state==State.Playing&&n<fps*260){
                        yield return end;
                        float elapsed=Time.realtimeSinceStartup-zero;
                        int target=fixedCapture?n:(int)(elapsed*fps);
                        if(n>target||state!=State.Playing)continue;
                        tex.ReadPixels(new Rect(0,0,width,height),0,0,false);
                        var raw=tex.GetRawTextureData();
                        if(raw.Length!=width*height*3){Log("RECORD invalid pixel count");break;}
                        fresh++;
                        while(n<=target && n<fps*260) {
                            stream.Write(raw,0,raw.Length);
                            index.WriteLine(n+","+elapsed.ToString("F4",Inv)+","+(home?"Title":s.Phase.ToString())+","+
                                s.Time+","+s.Motion.ToString("F4",Inv)+","+s.Split+","+s.Fixed.Waiting+","+s.Tidal.Waiting+
                                ","+s.Fixed.Passed+","+s.Tidal.Passed+RecordedLens());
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
