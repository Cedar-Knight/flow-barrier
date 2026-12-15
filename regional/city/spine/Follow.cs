#if CITY_FILM
using System;
using UnityEngine;
using TidalBarrier;

namespace TidalCity {
    // Playback follows the actual rail index recorded after each simulator
    // callback. Only interpolate between already published integer positions.
    internal sealed class Follow : IDisposable {
        private readonly Divider divider;
        private float previousTick,weight;
        private int newest;
        internal float blend,pose;
        private Vector3 target;
        internal bool working,inShot;
        private int joint;
        private string reason;
        internal Follow(Street street){divider=new Divider(street);}
        internal void Update(double reference,int at,string action,int state,bool back){
            pose=RailFrames.Pose(reference,out newest);
            bool transfer=state==(back?Street.Reserved:Street.Withdrawn);
            bool authorized=(action=="CLEAR_WAIT"||action=="REARM")&&transfer;
            bool inside=pose>0&&pose<Articulation.Steps;
            bool closed=state==Street.Withdrawn||state==Street.Reserved;
            working=authorized&&inside&&reference-at>416;
            reason=working?"MOVE":inside?"HOLD":closed?"CLOSED":state==3?"LOAN":"BASE";
            var t=(float)reference;
            float dt=Mathf.Max(0,t-previousTick);
            previousTick=t;
            bool focus=inside||authorized&&t-at>=192;
            weight=Mathf.Clamp01(weight+(focus?dt/160f:-dt/118f));
            // Initial establishing shot of the stationary hardware.
            if(t<328&&state==0)weight=Mathf.Clamp01((328f-t)/143f);
            blend=weight*weight*(3-2*weight);
            divider.Show(pose,closed,(int)reference);
            float u=pose/Articulation.Steps;
            float s=Mathf.Clamp01((u-.185f)/.63f);
            float index=7+57*(s*s*(3-2*s));
            joint=Mathf.FloorToInt(index);
            var p=Vector3.Lerp(divider.At(joint),divider.At(joint+1),index-joint);
            target=new Vector3(p.x,p.y+.45f,divider.site.middle.z+divider.site.sign*Alignment.MidTravel);
            inShot=blend>.001f;
        }
        internal void Aim(Vector3 midpoint,float yaw,float wide){
            var c=ToolsModifierControl.cameraController;
            var goal=Vector3.Lerp(midpoint,target,blend);
            var angle=new Vector2(Mathf.Lerp(yaw,yaw+4f,blend),Mathf.Lerp(56f,66f,blend));
            c.SetOverrideModeOn(goal,angle,Mathf.Lerp(wide,36f,blend));
        }
        internal string Progress(bool returning){
            float v=pose/Articulation.Steps;
            int n=Mathf.Clamp(Mathf.FloorToInt((returning?1f-v:v)*100f),0,99);
            return (returning?"护栏回移":"护栏横移")+"   ·   "+n+"%";
        }
        // Centre of two reflective tabs on a real link. A later independent
        // image check evaluates their projection and visibility in the footage.
        internal string Inspect(int frame,Camera c,System.IO.StreamWriter log,bool drawn){
            var f=divider.Beam(joint);
            Vector3 p=c.WorldToViewportPoint(f.position+f.up*.923f);
            if(!(p.z>0f&&p.x>.01f&&p.x<.99f&&p.y>.04f&&p.y<.96f))throw new Exception("Missing divider focus");
            var inv=Host.Inv;
            for(int j=Math.Max(0,joint-4);j<=joint+4;j++){
                var link=divider.Beam(j);
                var left=c.WorldToViewportPoint(link.TransformPoint(new Vector3(-.49f,.923f,0)));
                var right=c.WorldToViewportPoint(link.TransformPoint(new Vector3(.49f,.923f,0)));
                log.WriteLine(frame+","+j+","+left.x.ToString("F6",inv)+","+left.y.ToString("F6",inv)+","+
                    right.x.ToString("F6",inv)+","+right.y.ToString("F6",inv));
            }
            Rect r=c.rect;
            return ","+pose.ToString("R",inv)+","+newest+","+blend.ToString("R",inv)+","+joint+","+
                p.x.ToString("F5",inv)+","+p.y.ToString("F5",inv)+","+divider.residual.ToString("R",inv)+","+
                reason+","+(drawn?1:0)+","+r.x.ToString("R",inv)+","+r.y.ToString("R",inv)+","+
                r.width.ToString("R",inv)+","+r.height.ToString("R",inv);
        }
        public void Dispose(){divider.Dispose();}
    }
}
#endif
