using System;
using System.IO;
using System.Collections.Generic;
using ColossalFramework.UI;
using UnityEngine;
namespace TidalCity {
    // Match the running game, including the player's atlas and font.
    internal sealed partial class RoadHud {
        private readonly RoadLayer layer;
        private readonly UIView view;
        private readonly UIPanel panel;
        private readonly UILabel stamp,stops,observed,total,cursor,progress;
        private readonly UILabel[] local;
        private readonly UISprite played;
        private readonly UIButton runA,runB,change,focus,earlier,later;
        private readonly UILabel totalLabel,shareLabel,coverageLabel,studyLabel,low,mid,high,keyLabel;
        private readonly UISprite[] scaleBar=new UISprite[60];
        internal int clicks;
        private readonly Backdrop backdrop=new Backdrop();
        private const int Width=346;
        private Color32 Accent=new Color32(149,224,235,255);
        private Color32 Muted=new Color32(201,211,219,255);
        private Color32 White=new Color32(245,248,251,255);
        private T Put<T>(int x,int y,int width,int height) where T:UIComponent{
            var v=panel.AddUIComponent(typeof(T)) as T;
            v.autoSize=false;
            v.size=new Vector2(width,height);
            v.relativePosition=new Vector3(x,y,0);
            v.playAudioEvents=false;
            return v;
        }
        private UILabel Text(string value,int x,int y,int w,int h,float zoom,Color32 color,bool right=false){
            var text=Put<UILabel>(x,y,w,h);
            text.font=view.defaultFont;
            text.autoSize=false;
            text.wordWrap=false;
            text.textScale=zoom;
            text.textColor=color;
            text.textAlignment=right?UIHorizontalAlignment.Right:UIHorizontalAlignment.Left;
            text.verticalAlignment=UIVerticalAlignment.Middle;
            text.useOutline=false;text.text=value;
            return text;
        }
        private UIButton Button(string value,int x,int y,int w,Action action){
            var b=Put<UIButton>(x,y,w,38);
            b.font=view.defaultFont;
            b.atlas=view.defaultAtlas;
            b.textScale=.93f;b.text=value;b.textColor=White;
            b.normalBgSprite="ButtonMenu";
            b.hoveredBgSprite="ButtonMenuHovered";
            b.pressedBgSprite="ButtonMenuPressed";
            b.focusedBgSprite="ButtonMenuFocused";
            b.textPadding=new RectOffset(0,0,5,0);
            b.eventClicked+=delegate(UIComponent c,UIMouseEventParameter e){action();clicks++;};
            return b;
        }
        private UISprite Patch(Color32 c,int x,int y,int w,int h){
            var square=Put<UISprite>(x,y,w,h);
            square.atlas=view.defaultAtlas;square.spriteName="WhiteRect";
            square.color=c;square.isInteractive=false;
            return square;
        }
        internal void Select(int side,int step,bool detail){
            if(side<0||side>=layer.Sides)throw new Exception("Unknown comparison layer");
            layer.selected=side*layer.steps+Mathf.Clamp(step,0,layer.steps-1);
            layer.detail=detail;
            var r=layer.Current;
            var a=layer.MatchedControl;
            bool delta=layer.Changes;
            runA.normalBgSprite=side==0?"GenericTabFocused":"GenericTab";
            runB.normalBgSprite=side==1?"GenericTabFocused":"GenericTab";
            runA.textColor=side==0?White:Muted;runB.textColor=side==1?White:Muted;
            if(change!=null){
                change.normalBgSprite=delta?"GenericTabFocused":"GenericTab";
                change.textColor=delta?White:Muted;
            }
            stamp.text="模拟帧  "+r.frame.ToString("N0",Host.Inv);
            totalLabel.text=delta?"平均在途车辆变化":"平均在途车辆";
            shareLabel.text=delta?"静止占比差（百分点）":"近乎静止样本占比";
            coverageLabel.text=delta?"两轮均充足":"样本充足路段";
            studyLabel.text=delta?"路段差（百分点）":"试验路段  ·  静止占比";
            stops.text=delta?((r.Share-a.Share)*100).ToString("+0.0;-0.0;0.0",Host.Inv):(r.Share*100).ToString("F1",Host.Inv)+"%";
            observed.text=layer.Observed.ToString("N0",Host.Inv)+" / "+layer.count.ToString("N0",Host.Inv);
            float times=layer.SetSize;
            total.text=delta?((r.readings-a.readings)/times).ToString("+0;-0;0",Host.Inv):(r.readings/times).ToString("N0",Host.Inv);
            for(int j=0;j<scaleBar.Length;j++)scaleBar[j].color=layer.Shade(j*500/59-(delta?250:0));
            low.text=delta?"-25":"0%";
            mid.text=delta?"0":"25%";
            high.text=delta?"+25":"50% +";
            keyLabel.text=delta?"观测不足   ·   换向试验减未借道":"观测不足";
            for(int i=0;i<local.Length;i++)local[i].text=layer.StudyValue(i);
            int index=layer.selected%layer.steps+1;
            cursor.text=layer.Status(r)+"    "+index+" / "+layer.steps;
            progress.text="试验帧   "+r.tick.ToString("N0",Host.Inv);
            played.width=1040f*index/layer.steps;
            focus.text=detail?"返回全城":"查看试验路段";
            if(transport!=null)RefreshTransport();
            DrawMode();
        }
        // Exercise the actual in-game event handlers. The capture director
        // selects its next shot through the same controls as manual playback.
        internal void Navigate(int side,int step,bool detail){
            if(layer.Side!=side)(side==0?runA:side==1?runB:change).SimulateClick();
            if(layer.detail!=detail)focus.SimulateClick();
            int delta=step-layer.selected%layer.steps;
            for(int n=0;n<Math.Abs(delta);n++)(delta<0?earlier:later).SimulateClick();
            if(layer.selected!=side*layer.steps+step||layer.detail!=detail)throw new Exception("Replay input not applied");
        }
        internal void Exercise(){
            int i=layer.selected%layer.steps;
            Navigate(0,Math.Max(0,i-1),false);
            Navigate(1,i,true);
            Navigate(0,i,false);
            if(clicks!=6)throw new Exception("Replay control coverage "+clicks);
            Host.Log("Replay controls OK clicks="+clicks);
        }
        internal RoadHud(RoadLayer layer,bool interactive){
            this.layer=layer;
            view=UIView.GetAView();
            if(view==null||view.defaultAtlas==null)throw new Exception("No game UI");
            using(var file=new StreamWriter(Host.FileAt("atlas.txt"))){
                foreach(var s in view.defaultAtlas.sprites)file.WriteLine(s.name);
            }
            Host.Log("View "+view.fixedWidth+"x"+view.fixedHeight+" screen "+Screen.width+"x"+Screen.height);
            panel=view.AddUIComponent(typeof(UIPanel)) as UIPanel;
            panel.name="Tidal historical traffic";
            panel.atlas=view.defaultAtlas;
            panel.backgroundSprite="MenuPanel2";
            panel.size=new Vector2(Width,interactive?661:572);
            panel.relativePosition=new Vector3(28,38,0);
            panel.isInteractive=true;
            var icon=Put<UISprite>(17,12,42,42);
            icon.atlas=view.defaultAtlas;icon.spriteName="InfoIconTrafficCongestion";
            Text("交通流量",65,10,170,47,1.2f,White);
            Text("TIDAL",226,12,98,42,.89f,Accent,true);
            Patch(new Color32(143,172,189,95),15,60,316,1);
            bool trial=layer.trial!=null;
            Text(trial?"全城对照回放":"全城基线回放",20,67,310,32,1.03f,Accent);
            scopeTitle=Text(trial?"单路脚本试验  ·  过去 256 帧":"两次均未启用  ·  过去 256 帧",20,97,318,27,.85f,Muted);
            runA=Button(trial?"未借道":"记录 A",17,134,trial?97:153,()=>Select(0,layer.selected%layer.steps,layer.detail));
            runB=Button(trial?"换向试验":"记录 B",trial?118:175,134,trial?112:153,()=>Select(1,layer.selected%layer.steps,layer.detail));
            if(trial)change=Button("变化",234,134,94,()=>Select(2,layer.selected%layer.steps,layer.detail));
            foreach(var b in new[]{runA,runB,change}){
                if(b==null)continue;
                b.hoveredBgSprite="GenericTabHovered";
                b.focusedBgSprite="GenericTabFocused";
                b.pressedBgSprite="GenericTabPressed";
            }
            stamp=Text("",21,181,307,31,.96f,White);
            totalLabel=Text("",21,216,218,28,.88f,Muted);
            total=Text("",239,215,86,29,.96f,White,true);
            shareLabel=Text("",21,248,209,28,.89f,White);
            stops=Text("",213,245,112,34,1.13f,Accent,true);
            coverageLabel=Text("",21,281,165,27,.88f,Muted);
            observed=Text("",174,281,150,27,.88f,White,true);
            for(int j=0;j<60;j++)scaleBar[j]=Patch(layer.Shade(j*500/59),22+j*5,324,6,13);
            low=Text("",21,341,85,25,.84f,Muted);
            mid=Text("",149,341,48,25,.84f,Muted);
            mid.textAlignment=UIHorizontalAlignment.Center;
            high=Text("",224,341,99,25,.84f,Muted,true);
            Patch(layer.unknown,22,375,24,13);
            keyLabel=Text("",55,367,274,30,.80f,Muted);
            Patch(new Color32(143,172,189,95),15,402,316,1);
            Patch(layer.selectedColor,22,422,24,13);
            studyLabel=Text("",55,411,202,32,.90f,White);
            Text(layer.length.ToString("F0",Host.Inv)+" m",205,411,118,32,.93f,Accent,true);
            local=new UILabel[layer.focus.Length];
            bool compact=local.Length>2;
            for(int i=0;i<local.Length;i++){
                int left=compact?22+i/2*159:22;
                int line=443+27*(i%2);
                Text("路段 "+layer.focusSegments[i],left,line,compact?86:175,27,compact?.74f:.86f,Muted);
                local[i]=Text("",left+(compact?83:177),line,compact?66:124,28,compact?.74f:.93f,White,true);
            }
            earlier=Button("<",17,515,67,()=>Increment(-1));
            later=Button(">",90,515,67,()=>Increment(1));
            focus=Button("Corridor",163,515,165,()=>Select(layer.Side,layer.selected%layer.steps,!layer.detail));
            if(interactive){CreateTransport();ModeButton();PrepareDirections();SceneButton();}
            // Historical playback has its own clock. Cover unrelated balances
            // and the paused scene's live clock with an in-game transport bar.
            int y=(int)view.fixedHeight-154;
            panel.clipChildren=false;
            Patch(new Color32(32,41,47,255),-28,y,(int)view.fixedWidth,118);
            Patch(new Color32(96,111,119,255),-28,y,(int)view.fixedWidth,2);
            Text("历史交通",25,y+16,272,35,1.07f,White);
            cursor=Text("",25,y+55,302,35,.93f,Accent);
            Patch(new Color32(14,21,25,255),368,y+44,1050,22);
            played=Patch(new Color32(71,193,223,255),373,y+49,15,12);
            for(int k=0;k<=8;k++)Patch(new Color32(184,204,208,180),373+k*130,y+67,1,8);
            progress=Text("",1435,y+16,393,35,1.02f,White,true);
            clockNote=Text("底图已暂停  ·  每 128 帧更新着色",1435,y+55,393,35,.89f,Muted,true);
            CreateDistribution(y);
            panel.BringToFront();
            Select(0,layer.anchor,false);
        }
        internal void Isolate(){
            backdrop.Keep(view,panel,false);
        }
        internal void Dispose(){
            DisposeScene();
            backdrop.Dispose();
            if(panel!=null)UnityEngine.Object.Destroy(panel.gameObject);
        }
    }
}
