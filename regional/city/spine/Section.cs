#if CITY_FILM
using ColossalFramework.UI;
using UnityEngine;
using TidalBarrier;

namespace TidalCity {
    // A small, explicitly labelled plan strip retains the complete shape
    // when the player camera follows an individual part of the divider.
    internal sealed partial class LiveHud {
        private UISprite[] linksBar;
        private UILabel sectionState,sectionDistance;
        private int barY;
        private float lastPose=-1;
        private int lastState=-1;
        private UISprite Rect(Color32 c,int x,int y,int w,int h){
            var patch=panel.AddUIComponent<UISprite>();
            patch.atlas=view.defaultAtlas;patch.spriteName="WhiteRect";
            patch.relativePosition=new Vector3(x,y,0);patch.size=new Vector2(w,h);
            patch.color=c;patch.isInteractive=false;return patch;
        }
        private void CreateSection(){
            int y=barY=(int)view.fixedHeight-154;
            panel.clipChildren=false;
            var muted=new Color32(188,202,211,255);
            Rect(new Color32(32,41,47,255),-28,y,(int)view.fixedWidth,120);
            Rect(new Color32(96,111,119,255),-28,y,(int)view.fixedWidth,2);
            Text("分节护栏",24,y+14,278,36,1.05f,white);
            Text("136 节   ·   272 米",24,y+54,265,30,.92f,normal);
            Rect(new Color32(15,22,27,255),332,y+19,1112,72);
            var stroke=new Color32(69,87,99,255);
            for(int i=0;i<2;i++)Rect(stroke,344,y+31+46*i,1088,1);
            for(int i=0;i<=4;i++)Rect(stroke,344+i*272,y+23,1,64);
            Text("借道位",224,y+12,96,35,.81f,muted,true);
            Text("原  位",224,y+59,96,35,.81f,muted,true);
            linksBar=new UISprite[Articulation.Count];
            for(int i=0;i<linksBar.Length;i++)linksBar[i]=Rect(normal,344+i*8,y+75,8,5);
            sectionState=Text("",1468,y+13,363,37,1.03f,white,true);
            sectionDistance=Text("",1468,y+53,363,33,.87f,muted,true);
        }
        private void Section(int state,bool returning){
            float pose=follower.pose;
            if(pose==lastPose&&state==lastState)return;
            lastPose=pose;lastState=state;
            int a=(int)pose;int b=Mathf.Min(a+1,Articulation.Steps);
            var series=Articulation.Table.Z;
            for(int j=0;j<linksBar.Length;j++){
                float z=Mathf.Lerp((float)(series[a,j]+series[a,j+1]),(float)(series[b,j]+series[b,j+1]),pose-a)*.5f;
                linksBar[j].relativePosition=new Vector3(344+8*j,barY+75-z*(46f/(float)Articulation.Shift),0);
                linksBar[j].color=color;
            }
            float end=Mathf.Lerp((float)series[a,0],(float)series[b,0],pose-a);
            int centre=linksBar.Length/2;
            float middle=Mathf.Lerp((float)series[a,centre],(float)series[b,centre],pose-a);
            sectionState.text=state==0?"原向通行   2 + 2":state==3?"借道通行   3 + 1":returning?"归还中   2 + 1":"封口中   2 + 1";
            sectionState.textColor=color;
            sectionDistance.text="两端 "+end.ToString("F2",Host.Inv)+" 米     中部 "+middle.ToString("F2",Host.Inv)+" 米";
        }
    }
}
#endif
