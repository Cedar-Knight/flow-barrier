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
        private UILabel elapsed,sceneLabel;
        private UITextureSprite movie;
        private Texture2D frame;
        private SceneReader reader;
        private StreamWriter auditFilm;
        private int rate,length,shown,prior,pausedAt,saved=-1;
        private bool active,paused,finished,returnDetail,returnWhole,testing,testedPause;
        private float due,enteredScene;
        internal bool HasClip{get{return source!=null;}}
        internal bool InClip{get{return active;}}
        private void SceneButton(){
            var file=Host.FileAt("scene.txt");
            if(!File.Exists(file))return;
            if(scope==null||!layer.Overview)throw new Exception("Missing comparison for the film");
            source=File.ReadAllLines(file);
            if(source.Length!=6||(source[5]!="along"&&source[5]!="opposite"))throw new Exception("Scene manifest");
            Host.Log("Independent scene direction "+source[5]);
            rate=int.Parse(source[3]);length=int.Parse(source[4]);
            if(rate<12||rate>60||length<rate*4)throw new Exception("Scene dimensions");
            panel.height=772+FilmOffset;
            openFilm=Button("观看移栏实录   ·   同路另一次试验",17,701+FilmOffset,310,OpenFilm);
        }
        private void MakeCinema(){
            int w=Mathf.RoundToInt(view.fixedWidth),h=Mathf.RoundToInt(view.fixedHeight);
            int mw=Math.Min(w,(h-84)*16/9),mh=mw*9/16;
            int mx=(w-mw)/2,my=(h-84-mh)/2;
            var shade=Patch(new Color32(20,27,32,255),-28,-38,w,h);
            shade.isInteractive=true;cinema.Add(shade);
            movie=Put<UITextureSprite>(mx-28,my-38,mw,mh);
            movie.isInteractive=true;
            frame=new Texture2D(SceneReader.W,SceneReader.H,TextureFormat.RGB24,false);
            frame.filterMode=FilterMode.Bilinear;
            cinema.Add(movie);
            int bar=h-38-84;
            cinema.Add(Patch(new Color32(49,60,67,255),-28,bar,w,84));
            cinema.Add(Patch(new Color32(121,148,159,255),-28,bar,w,2));
            cinema.Add(sceneLabel=Text("移栏实录",21,bar+9,1040,32,1.03f,Accent));
            string note=source[5]=="opposite"?"与地图为同一道路，借道方向相反。此轮单独记录，按时间节选。":"与地图为同一路段，另一次试验。片段按先后顺序节选。";
            cinema.Add(Text(note,21,bar+42,1060,27,.84f,Muted));
            cinema.Add(elapsed=Text("",w-865,bar+22,380,36,.98f,White,true));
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
            active=true;
            BeginFilm();
        }
        private void BeginFilm(){
            EndReader();
            shown=0;finished=false;paused=false;due=0;saved=-1;
            movie.isVisible=false;
            holdFilm.text="暂停";elapsed.text="载入实录";
            sceneLabel.text="分节护栏   ·   游戏内实录";
            reader=new SceneReader(source[0],source[1],length);
            enteredScene=Time.realtimeSinceStartup;
        }
        private void ToggleFilm(){
            if(finished){BeginFilm();return;}
            paused=!paused;
            holdFilm.text=paused?"继续":"暂停";
            due=Time.realtimeSinceStartup;
        }
        private void CloseFilm(){
            EndReader();
            foreach(var c in cinema)c.isVisible=false;
            active=false;playing=false;
            if(layer.selected!=prior||layer.detail!=returnDetail||layer.all!=returnWhole)
                throw new Exception("Movie moved the map");
            if(auditFilm!=null){auditFilm.Dispose();auditFilm=null;}
            Host.Log("Clip returned map="+prior+" overview="+returnWhole+" road="+returnDetail);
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
            if(finished){
                if(!testing)return false;
                if(!testedPause||shown!=length||saved!=length-2)throw new Exception("Incomplete movie samples");
                closeFilm.SimulateClick();
                if(active||playing||reader!=null)throw new Exception("Movie did not return");
                Host.Log("Clip replay OK count="+shown+" pause resume back");
                return true;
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
                frame.LoadRawTextureData(bytes);frame.Apply(false);
                if(shown==0){movie.texture=frame;movie.isVisible=true;}
                elapsed.text=Seconds(shown/rate)+"    /    "+Seconds((length+rate-1)/rate);
                if(testing)auditFilm.WriteLine(shown+","+unity+","+(now-enteredScene).ToString("R",Host.Inv)+","+
                    sim.m_currentFrameIndex+","+prior+","+(returnDetail?1:0)+","+(returnWhole?1:0));
                shown++;
                if(shown>length)throw new IOException("Long clip");
                due=Math.Max(due+1f/rate,now);
            }finally{reader.Release(bytes);}
            return false;
        }
        internal void SampleScene(Texture2D capture){
            int f=shown-1;
            if(!active||!testing||f<=saved||(f!=5&&f!=length/4&&f!=length/2&&f!=3*length/4&&f!=length-2))return;
            if(!movie.isVisible||!closeFilm.isVisible)throw new Exception("Invisible movie");
            capture.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0);
            capture.Apply(false);
            File.WriteAllBytes(Host.FileAt("scene-"+f+".png"),capture.EncodeToPNG());
            saved=f;
        }
        internal void DisposeScene(){
            EndReader();
            if(auditFilm!=null){auditFilm.Dispose();auditFilm=null;}
            if(frame!=null){movie.texture=null;UnityEngine.Object.Destroy(frame);frame=null;}
        }
    }
}
