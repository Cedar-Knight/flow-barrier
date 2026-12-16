using System;
using System.IO;
using System.Collections.Generic;
using ColossalFramework;
using ColossalFramework.UI;
using UnityEngine;

namespace TidalCity {
    internal sealed partial class RoadHud {
        private readonly List<UIComponent> cinema=new List<UIComponent>();
        private string[] source;
        private UIButton openFilm,holdFilm,closeFilm;
        private readonly UIButton[] cues=new UIButton[3];
        private readonly int[] starts=new int[3];
        private static readonly string[] chapters={"护栏横移","车辆驶入","护栏归位"};
        private int origin,chapterTest=-1,capturedCue=-1;
        private UILabel elapsed,sceneLabel;
        private UITextureSprite movie;
        private Texture2D frame;
        private SceneReader reader;
        private StreamWriter auditFilm;
        private int rate,length,shown,prior,pausedAt,saved=-1;
        private bool active,paused,finished,returnDetail,returnWhole,testing,testedPause;
        private float due,enteredScene;
        private int sceneRounds,sceneDraws,textureCount;
        private uint scenePaint,sceneBackground;
        private long textureTime;
        private Camera maskedWorld;
        private int cameraSkips,worldMask;
        // DefaultTool uses the live world camera even behind the player.
        // Hide its geometry while keeping the camera and native UI alive.
        private void HideWorld(){
            var world=ToolsModifierControl.cameraController.m_camera;
            var ui=view.uiCamera;
            if(world==null||!world.enabled||ui==null||ui==world||!ui.enabled)return;
            if(world.cullingMask==0)return;
            maskedWorld=world;worldMask=world.cullingMask;
            maskedWorld.cullingMask=0;
        }
        private void ShowWorld(){
            if(maskedWorld!=null)maskedWorld.cullingMask=worldMask;
            maskedWorld=null;
        }
        internal bool HasClip{get{return source!=null;}}
        internal bool InClip{get{return active;}}
        private void SceneButton(){
            var file=Host.FileAt("scene.txt");
            if(!File.Exists(file))return;
            if(scope==null||!layer.Overview)throw new Exception("Missing comparison for the film");
            source=File.ReadAllLines(file);
            if(source.Length!=7||(source[5]!="along"&&source[5]!="opposite"))throw new Exception("Scene manifest");
            Host.Log("Independent scene direction "+source[5]);
            rate=int.Parse(source[3]);length=int.Parse(source[4]);
            if(rate<12||rate>60||length<rate*4)throw new Exception("Scene dimensions");
            string[] parts=source[6].Split(',');
            if(parts.Length!=3)throw new Exception("Missing film chapters");
            for(int i=0;i<3;i++){
                starts[i]=int.Parse(parts[i]);
                if(starts[i]<1||starts[i]>=length||(i>0&&starts[i]<=starts[i-1]))throw new Exception("Film chapters");
            }
            panel.height=772+FilmOffset;
            openFilm=Button("观看移栏实录   ·   同路另一次试验",17,701+FilmOffset,310,OpenFilm);
        }
        private void MakeCinema(){
            int w=Mathf.RoundToInt(view.fixedWidth),h=Mathf.RoundToInt(view.fixedHeight);
            int mw=Math.Min(w,(h-84)*16/9),mh=mw*9/16;
            int mx=(w-mw)/2,my=(h-84-mh)/2;
            var shade=Put<UITextureSprite>(-28,-38,w,h);
            shade.texture=Texture2D.whiteTexture;
            shade.color=new Color32(20,27,32,255);
            shade.isInteractive=true;cinema.Add(shade);
            movie=Put<UITextureSprite>(mx-28,my-38,mw,mh);
            movie.isInteractive=true;
            frame=new Texture2D(SceneReader.W,SceneReader.H,TextureFormat.RGB24,false);
            frame.filterMode=FilterMode.Bilinear;
            cinema.Add(movie);
            int bar=h-38-84;
            cinema.Add(Patch(new Color32(49,60,67,255),-28,bar,w,84));
            cinema.Add(Patch(new Color32(121,148,159,255),-28,bar,w,2));
            int cw=Math.Min(138,(w-1120)/3);
            if(cw<100)throw new Exception("Cinema requires a wider display");
            int labelWidth=w-643-3*(cw+9)-48;
            cinema.Add(sceneLabel=Text("移栏实录",21,bar+9,labelWidth,32,1.03f,Accent));
            string note;
            if(source[2]=="railF4")note="沿街出入受限。已绕开灯杆，中央带未改造。";
            else if(source[2]=="railF2")note="原位与 6 根灯杆重合。中央带高 30 厘米。";
            else note="保留中央带与路灯，实体净空未验证。";
            cinema.Add(Text(note,21,bar+42,labelWidth,27,.84f,Muted));
            for(int i=0;i<3;i++){
                int which=i;
                cinema.Add(cues[i]=Button(chapters[i],w-643-(3-i)*(cw+9),bar+22,cw,
                    delegate{BeginFilm(starts[which]);}));
            }
            cinema.Add(elapsed=Text("",w-632,bar+22,173,36,.92f,White,true));
            cinema.Add(holdFilm=Button("暂停",w-435,bar+22,145,ToggleFilm));
            cinema.Add(closeFilm=Button("返回交通视图",w-274,bar+22,196,CloseFilm));
            Host.Log("Clip screen "+w+" "+h+" "+mx+" "+my+" "+mw+" "+mh);
        }
        private void OpenFilm(){
            if(active)return;
            playing=false;
            prior=layer.selected;returnDetail=layer.detail;returnWhole=layer.all;
            if(cinema.Count==0)MakeCinema();
            foreach(var c in cinema)c.isVisible=true;
            panel.BringToFront();
            if(testing){
                scenePaint=layer.PaintSignature();sceneRounds=layer.rounds;sceneDraws=layer.drawn;
                sceneBackground=Singleton<SimulationManager>.instance.m_currentFrameIndex;
            }
            layer.screened=true;
            active=true;
            BeginFilm(0);
            HideWorld();
        }
        private void BeginFilm(int seek){
            EndReader();
            shown=origin=seek;finished=false;paused=false;due=0;saved=-1;
            movie.isVisible=false;
            holdFilm.text="暂停";elapsed.text="载入实录";
            sceneLabel.text=source[5]=="opposite"?"同路反向   ·   独立试验节选":"分节护栏   ·   同路独立试验节选";
            reader=new SceneReader(source[0],source[1],length,origin,rate);
            enteredScene=Time.realtimeSinceStartup;
        }
        private void ToggleFilm(){
            if(finished){BeginFilm(0);return;}
            paused=!paused;
            holdFilm.text=paused?"继续":"暂停";
            due=Time.realtimeSinceStartup;
        }
        private void CloseFilm(){
            ShowWorld();
            EndReader();
            foreach(var c in cinema)c.isVisible=false;
            active=false;playing=false;
            layer.screened=false;
            if(layer.selected!=prior||layer.detail!=returnDetail||layer.all!=returnWhole)
                throw new Exception("Movie moved the map");
            if(auditFilm!=null){auditFilm.Dispose();auditFilm=null;}
            Host.Log("Clip returned map="+prior+" overview="+returnWhole+" road="+returnDetail);
        }
        // Called only in the automated rehearsal, after the traffic map has redrawn.
        internal void VerifyReturn(Texture2D capture){
            var sim=Singleton<SimulationManager>.instance;
            if(!testing||active||layer.screened||!layer.enabled||layer.selected!=prior||
                   !sim.SimulationPaused||sim.m_currentFrameIndex!=sceneBackground||
                   layer.frame!=Time.frameCount||layer.PaintSignature()!=scenePaint||
                   layer.rounds<=sceneRounds||layer.drawn!=sceneDraws||!layer.detail||!layer.all||!layer.Changes)
                throw new Exception("Expected a fresh redraw of the same traffic layer");
            capture.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0);
            capture.Apply(false);
            File.WriteAllBytes(Host.FileAt("restored-map.png"),capture.EncodeToPNG());
            double ms=1000.0*textureTime/System.Diagnostics.Stopwatch.Frequency;
            var cam=ToolsModifierControl.cameraController.m_camera;
            Host.Log("World mask held "+cameraSkips+" restored="+
                     (cam.enabled&&(cameraSkips==0||cam.cullingMask==worldMask))+" original="+worldMask+" current="+cam.cullingMask);
            Host.Log("Map redrawn "+sceneBackground+" "+scenePaint+" "+layer.drawn+" "+
                     (layer.rounds-sceneRounds)+" "+textureCount+" "+ms.ToString("F3",Host.Inv));
        }
        private void EndReader(){
            if(reader!=null){reader.Dispose();reader=null;}
        }
        private static string Seconds(int value){
            return (value/60).ToString("00")+":"+(value%60).ToString("00");
        }
        internal void TestScene(){
            if(!HasClip||!layer.all||!layer.detail||!layer.Changes)throw new Exception("Scene entry not in study view");
            testing=true;
            auditFilm=new StreamWriter(Host.FileAt("scene.csv"));
            auditFilm.WriteLine("index,unity,seconds,game_frame,map,detail,whole");
            openFilm.SimulateClick();
            if(!active||playing)throw new Exception("Scene button");
        }
        internal bool TickScene(){
            if(!active)return false;
            var sim=Singleton<SimulationManager>.instance;
            if(!sim.SimulationPaused||layer.selected!=prior||layer.all!=returnWhole||layer.detail!=returnDetail)
                throw new Exception("Map changed under viewer");
            int unity=Time.frameCount;
            if(testing&&chapterTest>=0&&capturedCue==chapterTest){
                if(shown!=starts[chapterTest]+1)throw new Exception("Cue timing");
                if(chapterTest<2){chapterTest++;cues[chapterTest].SimulateClick();return false;}
                if(layer.rounds!=sceneRounds||!layer.screened)throw new Exception("Background overlay still running");
                closeFilm.SimulateClick();
                if(active||playing||reader!=null)throw new Exception("Movie did not return");
                Host.Log("Clip replay OK count="+length+" pause resume back");
                return true;
            }
            if(finished){
                if(!testing)return false;
                if(!testedPause||shown!=length||saved!=length-2)throw new Exception("Incomplete movie samples");
                chapterTest=0;
                cues[0].SimulateClick();
                return false;
            }
            if(testing&&!testedPause&&shown>=rate){
                if(!paused){
                    holdFilm.SimulateClick();pausedAt=unity;
                    if(!paused)throw new Exception("Pause failed");
                }
                if(unity-pausedAt<12)return false;
                if(shown!=rate)throw new Exception("Film moved while paused");
                holdFilm.SimulateClick();testedPause=true;
                if(paused)throw new Exception("Resume failed");
            }
            float now=Time.realtimeSinceStartup;
            if(paused||now<due)return false;
            bool ended;
            var bytes=reader.Next(out ended);
            if(ended){
                if(shown!=length)throw new IOException("Short clip");
                EndReader();finished=true;holdFilm.text="重播";elapsed.text="实录结束";
                return false;
            }
            if(bytes==null)return false;
            try{
                long start=testing?System.Diagnostics.Stopwatch.GetTimestamp():0L;
                frame.LoadRawTextureData(bytes);frame.Apply(false);
                if(testing){
                    textureTime+=System.Diagnostics.Stopwatch.GetTimestamp()-start;textureCount++;
                    if(maskedWorld!=null&&maskedWorld.enabled&&maskedWorld.cullingMask==0)cameraSkips++;
                }
                if(shown==origin){movie.texture=frame;movie.isVisible=true;}
                if(testing&&chapterTest>=0)paused=true;
                elapsed.text=Seconds(shown/rate)+"    /    "+Seconds((length+rate-1)/rate);
                if(testing&&chapterTest<0)auditFilm.WriteLine(shown+","+unity+","+(now-enteredScene).ToString("R",Host.Inv)+","+
                    sim.m_currentFrameIndex+","+prior+","+(returnDetail?1:0)+","+(returnWhole?1:0));
                shown++;
                if(shown>length)throw new IOException("Long clip");
                due=Math.Max(due+1f/rate,now);
            }finally{reader.Release(bytes);}
            return false;
        }
        internal void SampleScene(Texture2D capture){
            int f=shown-1;
            if(active&&testing&&chapterTest>=0&&f==starts[chapterTest]&&movie.isVisible&&capturedCue<chapterTest){
                capture.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0);
                capture.Apply(false);
                File.WriteAllBytes(Host.FileAt("jump-"+chapterTest+".png"),capture.EncodeToPNG());
                Host.Log("Verified chapter index="+chapterTest+" frame="+f);
                capturedCue=chapterTest;
                return;
            }
            if(!active||!testing||chapterTest>=0||f<=saved||(f!=5&&f!=length/4&&f!=length/2&&f!=3*length/4&&f!=length-2))return;
            if(!movie.isVisible||!closeFilm.isVisible)throw new Exception("Invisible movie");
            capture.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0);
            capture.Apply(false);
            File.WriteAllBytes(Host.FileAt("scene-"+f+".png"),capture.EncodeToPNG());
            saved=f;
        }
        internal void DisposeScene(){
            ShowWorld();
            layer.screened=false;
            EndReader();
            if(auditFilm!=null){auditFilm.Dispose();auditFilm=null;}
            if(frame!=null){movie.texture=null;UnityEngine.Object.Destroy(frame);frame=null;}
        }
    }
}
