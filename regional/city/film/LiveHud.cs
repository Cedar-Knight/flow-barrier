using System;
using ColossalFramework;
using ColossalFramework.UI;
using UnityEngine;
using Bezier=ColossalFramework.Math.Bezier3;

namespace TidalCity {
    // Draw a thin guide on each side of the selected lane. These lines
    // belong to the measurement UI. They do not represent a physical barrier.
    internal sealed partial class LiveHud : TrafficLayer,IDisposable {
        private readonly Backdrop backdrop=new Backdrop();
        private readonly UIView view;
        private readonly UIPanel panel;
        private readonly UILabel stage,status,frame,counters;
        internal readonly Vector3 a,b;
        internal readonly float distance,yaw;
        internal int drawn;
        internal int heading;
#if CITY_RAIL
        internal readonly Follow follower;
        internal bool borderDrawn;
#endif
        private int aim;
        private readonly Bezier[] border;
        private readonly Bezier[][] guides=new Bezier[3][];
        private Color32 color;
        private bool active;
        private readonly Color32 closed=new Color32(255,178,69,255);
        private readonly Color32 reversed=new Color32(148,214,102,255);
        private readonly Color32 normal=new Color32(119,217,240,255);
        private readonly Color32 white=new Color32(245,248,251,255);
        private UILabel Text(string value,int x,int y,int w,int h,float size,Color32 tint,bool right=false){
            var v=panel.AddUIComponent<UILabel>();
            v.font=view.defaultFont;v.autoSize=false;v.wordWrap=false;
            v.relativePosition=new Vector3(x,y,0);v.size=new Vector2(w,h);
            v.textAlignment=right?UIHorizontalAlignment.Right:UIHorizontalAlignment.Left;
            v.verticalAlignment=UIVerticalAlignment.Middle;v.textColor=tint;v.textScale=size;v.text=value;
            return v;
        }
        internal LiveHud(Street street){
#if CITY_RAIL
            follower=new Follow(street);
            follower.Update(0,0,"BASE",0,false);
#endif
            var first=street.links[0];
            var last=street.links[street.links.Length-1];
            a=first.witness[first.towardsEnd?0:16];
            b=last.witness[last.towardsEnd?16:0];
            Vector3 d=b-a;
            distance=Mathf.Max(158f,d.magnitude*.84f);
            yaw=Mathf.Atan2(-d.z,d.x)*Mathf.Rad2Deg+8f;
            Vector3 axis=Vector3.Cross(Vector3.up,d).normalized*1.42f;
            border=new Bezier[street.links.Length*2];
            for(int i=0;i<guides.Length;i++)guides[i]=new Bezier[street.links.Length*2];
            int count=0;
            int mark=0;
            foreach(var link in street.links){
                var v=link.witness;
                var at=v[8]+Vector3.up*.11f;
                var forward=(v[10]-v[6]).normalized*(link.towardsEnd?1f:-1f);
                var lateral=Vector3.Cross(Vector3.up,forward).normalized;
                for(int side=-1;side<=1;side+=2){
                    Vector3 offset=axis*side+Vector3.up*.08f;
                    border[count++]=new Bezier{a=v[0]+offset,b=Vector3.Lerp(v[5],v[6],.333f)+offset,
                        c=Vector3.Lerp(v[10],v[11],.667f)+offset,d=v[16]+offset};
                    var edge=lateral*side*1.04f;
                    guides[0][mark]=Stroke(at+forward+edge,at-forward);
                    guides[1][mark]=Stroke(at+forward+edge,at-forward-edge);
                    guides[2][mark]=Stroke(at-forward+edge,at+forward);
                    mark++;
                }
            }
            view=UIView.GetAView();
            panel=view.AddUIComponent(typeof(UIPanel)) as UIPanel;
            panel.name="Tidal road test";panel.atlas=view.defaultAtlas;panel.backgroundSprite="MenuPanel2";
            panel.size=new Vector2(350,224);panel.relativePosition=new Vector3(28,38,0);
            var icon=panel.AddUIComponent<UISprite>();icon.atlas=view.defaultAtlas;
            icon.spriteName="InfoIconTrafficCongestion";icon.size=new Vector2(42,42);icon.relativePosition=new Vector3(15,10,0);
            Text("潮汐车道",66,12,175,40,1.18f,white);
            Text("时序试验",209,12,120,40,.92f,normal,true);
            stage=Text("",21,62,315,38,1.11f,white);
            status=Text("",21,103,316,31,.94f,white);
            counters=Text("等待第一次扫描",21,137,316,30,.87f,white);
            frame=Text("",21,171,316,32,.87f,new Color32(198,206,217,255));
#if CITY_RAIL
            CreateSection();
#endif
            active=true;
            RenderManager.RegisterRenderableManager(this);
            panel.BringToFront();
        }
        private static Bezier Stroke(Vector3 a,Vector3 b){
            return new Bezier{a=a,b=Vector3.Lerp(a,b,.33f),c=Vector3.Lerp(a,b,.67f),d=b};
        }
        internal void Scan(int t,int bodies,int units,int unresolved){
            if(t==0)return;
            counters.text=unresolved>0?"扫描未确认   ·   暂缓切换":"上次扫描    车身 "+bodies+"    路径单元 "+units;
        }
        internal void Show(int t,string action,int state,bool returning){
            if(t<64||Time.frameCount%12==0)backdrop.Keep(view,panel,false);
            var camera=ToolsModifierControl.cameraController;
#if CITY_RAIL
            follower.Aim((a+b)*.5f,yaw,distance);
#else
            camera.SetOverrideModeOn((a+b)*.5f,new Vector2(yaw,56),distance);
#endif
            color=state==0?normal:state==3?reversed:closed;
            aim=state==0?-1:state==3?1:0;
            stage.textColor=color;
            if(state==0){
                stage.text=action=="CANCEL_SAME_DIRECTION"?"取消借用   ·   保持原向":
                    action=="ASK"?"申请借道   ·   等待车隙":
                    action=="RESTORED"?"已归还   ·   恢复原向":"原向通行";
                status.text="向右 2 车道      向左 2 车道";
            }else if(state==3){
                stage.text=action=="ASK_RETURN"?"申请归还   ·   等待清空":"借用中   ·   反向开放";
                status.text="向右 3 车道      向左 1 车道";
            }else{
                string message="等待清空";
                switch(action){
                    case "DROP":case "NO_SIGNAL":message="缺少清空信号";break;
                    case "CLEAR_WAIT":case "REARM":message="持续复核";break;
                    case "PROTECTED_HOLD":message="占用复现";break;
                    case "INVERT_CLOSED":message="方向已变更";break;
                }
                stage.text=(returning?"归还中":"借用前")+"   ·   "+message;
                status.text="标记车道已封口，暂停放行";
#if CITY_RAIL
                if(follower.working){
                    stage.text=follower.Progress(returning);
                    status.text="车道已封口，逐帧复核净空";
                }else if(follower.pose>0&&follower.pose<416){
                    stage.text="护栏暂停   ·   等待复核";
                }
#endif
            }
            frame.text="原生车流    ·    试验帧  "+t.ToString("N0",Host.Inv);
#if CITY_RAIL
            Section(state,returning);
#endif
        }
        public override void EndOverlay(RenderManager.CameraInfo info){
            if(!active)return;
            var overlay=Singleton<RenderManager>.instance.OverlayEffect;
            Color tint=color;tint.a=.9f;
#if CITY_RAIL
            borderDrawn=!follower.inShot;
            if(borderDrawn)
#endif
            {
#if CITY_RAIL
                foreach(var b in border)overlay.DrawBezier(info,tint,b,.14f,.05f,.05f,-1f,1600f,false,true);
#else
                foreach(var b in border)overlay.DrawBezier(info,tint,b,.31f,.05f,.05f,-1f,1600f,false,true);
#endif
                foreach(var b in guides[aim+1])overlay.DrawBezier(info,tint,b,.39f,.03f,.03f,-1f,1600f,false,true);
            }
            heading=aim;
            drawn=Time.frameCount;
        }
        public void Dispose(){
            active=false;
#if CITY_RAIL
            follower.Dispose();
#endif
            backdrop.Dispose();
            if(panel!=null)UnityEngine.Object.Destroy(panel.gameObject);
        }
    }
}
