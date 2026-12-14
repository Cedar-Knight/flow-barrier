using System;
using UnityEngine;

namespace TidalBarrier {
    public sealed partial class Host {
        private Font cn,latin;
        private GUIStyle writing;
        private Texture2D circle,logo,playIcon,pauseIcon;
        private const int Ink=0x0B1823,Panel=0x102330,Panel2=0x1F3545,Stroke=0x344C5B,
            Paper=0xF4F9FB,Muted=0xB4C8D6,Mint=0x4BE5BF,Ice=0x88BFFF,
            Orange=0xFFCA65,Coral=0xFF847D;
        private float screenW,screenH,mid,edge;
        private static Color Hue(int value,float alpha=1f){
            Color c=Paint.RGB(value);c.a=alpha;return c;
        }
        private void InitHud(){
            if(circle!=null&&cn!=null&&latin!=null)return;
            cn=Font.CreateDynamicFontFromOSFont(new[]{"Microsoft YaHei","Microsoft YaHei UI","SimHei","Arial"},24);
            latin=Font.CreateDynamicFontFromOSFont("Segoe UI",26);
            circle=Icon(0);logo=Icon(1);playIcon=Icon(2);pauseIcon=Icon(3);
        }
        private void ReleaseHud(){
            foreach(var item in new UnityEngine.Object[]{cn,latin,circle,logo,playIcon,pauseIcon})
                if(item!=null)Destroy(item);
        }
        private static Texture2D Icon(int kind){
            const int n=96;
            var t=new Texture2D(n,n,TextureFormat.RGBA32,true);
            t.wrapMode=TextureWrapMode.Clamp;
            t.filterMode=FilterMode.Bilinear;
            for(int j=0;j<n;j++)for(int i=0;i<n;i++){
                float x=(i+.5f)/n,y=(j+.5f)/n;
                float alpha;
                if(kind==0)alpha=Mathf.Clamp01(.5f+n*(.5f-Mathf.Sqrt((x-.5f)*(x-.5f)+(y-.5f)*(y-.5f))));
                else if(kind==1){
                    if(y<.5f){x=1-x;y=1-y;}
                    float d=Mathf.Abs(y-.704f);
                    alpha=((x>.03f&&x<.87f&&d<.077f)||(x>.52f&&d<.235f&&x+d<.997f&&x+d>.771f))?1:0;
                }else if(kind==2)alpha=x>.17f&&x+1.64f*Mathf.Abs(y-.5f)<.962f?1:0;
                else alpha=Mathf.Abs(x-.5f)>.105f&&Mathf.Abs(x-.5f)<.35f&&Mathf.Abs(y-.5f)<.43f?1:0;
                t.SetPixel(i,j,new Color(1,1,1,alpha));
            }
            t.Apply(true,true);
            return t;
        }
        private static bool Painting {get{return Event.current.type==EventType.Repaint;}}
        private static void Fill(float x,float y,float w,float h){
            if(w>0 && h>0)GUI.DrawTexture(new Rect(x,y,w,h),Texture2D.whiteTexture);
        }
        private static void Stamp(Texture2D t,float x,float y,float d,int c){
            if(!Painting)return;
            GUI.color=Hue(c);
            GUI.DrawTexture(new Rect(x,y,d,d),t);
            GUI.color=Color.white;
        }
        private void Box(float x,float y,float w,float h,int c,float radius=0,float a=1f){
            if(!Painting||w<=0||h<=0)return;
            GUI.color=Hue(c,a);
            float r=Mathf.Min(radius,Mathf.Min(w,h)/2);
            if(r<1)Fill(x,y,w,h);
            else{
                Fill(x+r,y,w-2*r,h);
                Fill(x,y+r,r,h-2*r);
                Fill(x+w-r,y+r,r,h-2*r);
                GUI.DrawTextureWithTexCoords(new Rect(x,y,r,r),circle,new Rect(0,.5f,.5f,.5f));
                GUI.DrawTextureWithTexCoords(new Rect(x+w-r,y,r,r),circle,new Rect(.5f,.5f,.5f,.5f));
                GUI.DrawTextureWithTexCoords(new Rect(x,y+h-r,r,r),circle,new Rect(0,0,.5f,.5f));
                GUI.DrawTextureWithTexCoords(new Rect(x+w-r,y+h-r,r,r),circle,new Rect(.5f,0,.5f,.5f));
            }
            GUI.color=Color.white;
        }
        private void Sheet(float x,float y,float w,float h,float radius=14,float opacity=.955f){
            Box(x,y+4,w,h,0x000000,radius,.20f);
            Box(x,y,w,h,Ink,radius,opacity);
            Box(x+radius,y,w-radius*2,1,Paper,0,.12f);
        }
        private void Text(float x,float y,float w,float h,string value,int size,int color,
                          int align=-1,bool bold=false,bool english=false){
            if(!Painting)return;
            if(writing==null)writing=new GUIStyle(GUI.skin.label) {wordWrap=false,clipping=TextClipping.Clip,
                padding=new RectOffset(),margin=new RectOffset(),richText=false};
            writing.font=english?latin:cn;
            writing.fontSize=size;
            writing.normal.textColor=Hue(color);
            writing.fontStyle=bold?FontStyle.Bold:FontStyle.Normal;
            writing.alignment=align<0?TextAnchor.MiddleLeft:align==0?TextAnchor.MiddleCenter:TextAnchor.MiddleRight;
            GUI.Label(new Rect(x,y,w,h),value,writing);
        }
        private bool Click(float x,float y,float w,float h,Button key,string name,int style=0,
                         int size=18,bool locked=false,Texture2D icon=null,bool dialog=false){
            Rect r=new Rect(x,y,w,h);
            bool enabled=!locked&&(!confirm||dialog);
            bool over=enabled&&r.Contains(Event.current.mousePosition);
            int bg=style==1?(over?0x85F9D9:Mint):style==2?(over?0xFAABA1:Coral):
                   style==3?(over?0x25443F:0x1A3D3A):over?Stroke:Panel2;
            int fg=style==1||style==2?Ink:style==3?Mint:Paper;
            Box(x,y,w,h,locked?Panel:bg,9);
            float inset=icon==null?0:21;
            if(icon!=null) Stamp(icon,x+16,y+h/2-10,20,locked?Muted:fg);
            Text(x+inset,y,w-inset,h,name,size,locked?Muted:fg,0,style==1||style==2);
            bool hit=enabled&&GUI.Button(r,GUIContent.none,GUIStyle.none);
            if(hit)Press(key);
            return hit;
        }
        private void Brand(float x,float y,bool title){
            Stamp(logo,x,y+5,31,Mint);
            Text(x+42,y,100,40,"TIDAL",27,Paper,-1,true,true);
            if(title){
                Box(x+139,y+8,1,24,Stroke);
                Text(x+158,y,157,40,"潮汐车道",21,Paper,-1,true);
            }
        }
        private static string Label(Demand d){return d==Demand.Morning?"早高峰":d==Demand.Evening?"晚高峰":"均衡流量";}
        private string Split(int n){return n+" + "+(4-n);}
        private static string One(double n){return n.ToString("0.0",Inv);}
        private void Profiles(float x,float y,float size){
            for(int i=0;i<3;i++){
                var profile=(Demand)i;
                Click(x+(size+7)*i,y,size,42,Button.Morning+i,Label(profile),
                      profile==choice?1:0,18,Changing);
            }
        }
        private void DrawScreen(){
            bool loading=state==State.Menu||state==State.Loading;
            if(loading){
                if(started<=0||Time.realtimeSinceStartup-started<1f)return;
                InitHud();
            }else if(state!=State.Playing||s==null||circle==null)return;
            GUI.depth=-2000;
            float scale=Mathf.Min(Screen.width/1600f,Screen.height/900f);
            var saved=GUI.matrix;
            Color foreground=GUI.color;
            Color oldContent=GUI.contentColor;
            try{
                GUI.matrix=Matrix4x4.Scale(new Vector3(scale,scale,1));
                GUI.color=GUI.contentColor=Color.white;
                screenW=Screen.width/scale;screenH=Screen.height/scale;
                mid=screenW*.5f;edge=mid-771;
                if(loading){
                    if(state==State.Menu)Box(0,0,screenW,screenH,Ink,0,.75f);
                    Sheet(mid-350,36,700,80,16,.99f);
                    Brand(mid-322,56,false);
                    string info=state==State.Menu?"即将自动加载专用场景，请稍候":"正在加载试验城市，进入后按空格开始";
                    Text(mid-162,56,456,40,info,19,Paper);
                    int second=(int)(Time.realtimeSinceStartup-started);
                    Text(mid+257,56,66,40,second+" s",18,Mint,1,false,true);
                    return;
                }
                if(!hide){
                    if(home)Welcome();
                    else{
                        Header();
                        if(Complete)Results();
                        else Live();
                    }
                }
                if(confirm)Question();
            }finally{
                GUI.matrix=saved;
                GUI.color=foreground;
                GUI.contentColor=oldContent;
            }
        }
    }
}
