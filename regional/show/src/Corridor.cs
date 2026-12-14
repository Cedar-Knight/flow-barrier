using System;
using System.Collections.Generic;
using UnityEngine;

namespace TidalBarrier {
    // World geometry is presentation only. RoadRun owns the observed lanes and their direction.
    internal sealed partial class Corridor : IDisposable {
        private const int Steel=0x465363,Slate=0x2C3846,Charcoal=0x192632,Rubber=0x141A21,
            Aluminum=0xA7B5BE,White=0xEDF3F1,Gray=0x909DA4,Gold=0xFFC63A,Orange=0xF48E13,
            Aqua=0x25E3BF,Blue=0x70A8FF,Red=0xFF493D,Glass=0x193A50;
        private const float Street=.09f,Mark=Street+.022f;
        private readonly GameObject root;
        private readonly Paint paint;
        private readonly List<Batch> parts=new List<Batch>();
        private readonly Batch wall,signals,truck,flash;
        private readonly Transform[] axles=new Transform[4];
        private readonly Transform guides;
        private int lastPhase=-1;
        private float lastPosition=999;
        internal Corridor() {
            root=new GameObject("Tidal • Live comparison");
            root.transform.position=Stage.Origin;
            paint=new Paint();
            for(int r=0;r<2;r++) {
                Pave(r);
                AddPortals(r);
                AddRails(r);
            }
            var fixedWall=Make("Fixed barrier",0,true,false);
            BuildDivider(fixedWall,null);
            var fixedLights=Make("Fixed layout marks",0,false,false);
            Direct(fixedLights,null);
            wall=Make("Transfer barrier",1,true,true);
            signals=Make("Direction indications",1,false,true);
            truck=Make("1.0 transfer machine",1,true,false);
            flash=Make("Amber beacons",1,false,false);
            Machine(truck,flash);
            guides=RunningGear();
            BuildSpine();
            Update(new Snapshot());
        }

        private Batch Make(string label,int board,bool lit,bool dynamicMesh,bool road=false) {
            var x=new Batch(label,root.transform,paint,lit,dynamicMesh,road);
            x.Root.localPosition=new Vector3(0,0,Stage.Middle(board));
            parts.Add(x);
            return x;
        }
        private void Pave(int r) {
            var b=Make("Asphalt",r,true,false,true);
            for(int i=0;i<4;i++) b.Tarmac((i-1.5f)*Stage.Pitch,Stage.Pitch,207,Street);
            b.Tarmac(11.9f,3.8f,207,Street);
            b.Tarmac(-11.9f,3.8f,207,Street);
            b.Finish();
            var road=Make("Lines and rumble strips",r,true,false);
            int color=r==0 ? 0x568CD3:0x0BAE94;
            for(int i=1;i<4;i++)for(int j=-10;j<=10;j++)
                road.Plane(j*8f,Mark,(i-2)*Stage.Pitch,4.7f,.16f,White);
            for(int sign=-1;sign<=1;sign+=2){
                road.Plane(0,Mark,sign*9.92f,196,.21f,White);
                road.Plane(0,Mark,sign*10.75f,196,1.35f,Slate);
                road.Plane(0,Mark,sign*11.75f,202,.57f,color);
                road.Plane(0,Mark,sign*12.90f,206,1.60f,Charcoal);
                for(int j=-37;j<=37;j++)road.Line(j*2.2f,sign*10.18f,j*2.2f+sign*.92f,sign*11.29f,Mark+.01f,.18f,Gray);
                for(int j=0;j<4;j++)road.Plane(sign*70.8f,Mark,(j-1.5f)*5, .24f,4.5f,White);
            }
            road.Finish();
        }
        private void AddRails(int r) {
            var b=Make("Steel side rails",r,true,false);
            foreach(int s in new[]{-1,1}){
                b.Box(0,.28f,s*12.13f,206,.38f,.53f,Gray);
                b.Box(0,.84f,s*12.13f,206,.26f,.24f,Aluminum);
                b.Box(0,.97f,s*12.13f,206,.054f,.29f,White);
                for(int i=-32;i<=32;i++){
                    float x=2.75f*i;
                    b.Box(x,.52f,s*12.13f,.18f,.87f,.26f,Steel);
                    if((i&1)==0){
                        b.Box(x,1.08f,s*12.13f,.27f,.24f,.32f,Charcoal);
                        b.Box(x,1.22f,s*12.13f,.23f,.08f,.3f,Gold);
                    }
                }
            }
            b.Finish();
        }
        private void AddPortals(int r) {
            int trim=r==0?0x4C8EDB:0x19BF9F;
            var b=Make("Entry canopies",r,true,false);
            foreach(int sign in new[]{-1,1}) {
                float x=sign*90;
                // Entry and exit sensors lie under the roof, beyond the last visible stripe.
                b.Box(x,6.55f,0,27,.78f,26.4f,Steel);
                b.Box(x,7f,0,27.40f,.19f,26.8f,Slate);
                b.Box(76.41f*sign,6.12f,0,.48f,.63f,26.53f,trim);
                b.Box(103f*sign,3.13f,0,.6f,6.16f,26.3f,Charcoal);
                for(int i=-2;i<=2;i++) {
                    b.Box(x,7.13f,5.02f*i,25.05f,.14f,4.5f,Glass);
                    for(int j=-5;j<=5;j++) b.Box(x+2.3f*j,7.22f,5.02f*i,.068f,.041f,4.49f,Gray);
                }
                foreach(int h in new[]{-1,1}) {
                    b.Box(x,3.1f,h*12.87f,26f,6.1f,.46f,Slate);
                    for(int i=0;i<=4;i++){
                        float xp=sign*(77.6f+i*6.2f);
                        b.Box(xp,3.12f,h*12.75f,1.4f,6.21f,1.7f,Aluminum);
                        b.Box(xp,2.13f,h*12.75f,1.43f,1.79f,1.74f,trim);
                    }
                }
                b.Box(74.25f*sign,5.78f,0,.3f,.36f,24.8f,Steel);
                for(int lane=0;lane<4;lane++){
                    float z=(lane-1.5f)*5f;
                    b.Box(74.8f*sign,6.5f,z,3.5f,.74f,4.35f,Rubber);
                    b.Box(74.8f*sign,6.9f,z,3.55f,.07f,4.4f,Aluminum);
                    b.Box(74.8f*sign,6.98f,z,3.36f,.11f,4.21f,Charcoal);
                }
            }
            b.Finish();
        }
        private static void Arrow(Batch b,float x,float y,float z,float len,float w,int sign,int color) {
            b.Plane(x-sign*len*.065f,y,z,len*.82f,w*.23f,color);
            float t=x+sign*.5f*len;
            b.Line(t-sign*.34f*len,z+w*.46f,t,z,y,w*.215f,color);
            b.Line(t-sign*.34f*len,z-w*.46f,t,z,y,w*.215f,color);
        }
        private static void Cross(Batch b,float x,float y,float z,float size,int c) {
            float d=size*.5f;
            b.Line(x-d,z-d,x+d,z+d,y,size*.22f,c);
            b.Line(x-d,z+d,x+d,z-d,y,size*.22f,c);
        }
        private static void Direct(Batch b,Snapshot s) {
            b.Start();
            int n=s==null?2:s.Split;
            for(int i=0;i<4;i++) {
                float z=(i-1.5f)*Stage.Pitch;
                bool closing=s!=null && s.Strip==i;
                bool lent=i==2 && n==3 || i==1 && n==1;
                int dir=i<n ? 1:-1;
                int c=closing?Red:dir==1?Aqua:Blue;
                if(lent||closing){
                    for(int j=-1;j<=1;j+=2) {
                        b.Plane(0,Mark+.009f,z+2.04f*j,146,.115f,c);
                        for(int k=-18;k<=18;k++)
                            b.Plane(4*k,Mark+.01f,z+1.82f*j,.56f,.09f,c);
                    }
                }
                for(int e=-1;e<=1;e+=2){
                    if(closing)Cross(b,74.8f*e,7.07f,z,2.25f,Red);
                    else Arrow(b,74.8f*e,7.07f,z,2.68f,2.24f,dir,c);
                    int laneColor=closing?Red:e*dir==-1?Aqua:Red;
                    b.Plane(74.8f*e,7.06f,z-1.81f,2.99f,.18f,laneColor);
                    float xx=73.02f*e;
                    b.Face(new Vector3(xx,6.26f,z-1.84f),new Vector3(xx,6.78f,z-1.84f),
                           new Vector3(xx,6.78f,z+1.84f),new Vector3(xx,6.26f,z+1.84f),laneColor);
                }
                for(int a=-3;a<=3;a++){
                    if(closing)Cross(b,a*21.1f,Mark+.013f,z,2.26f,Red);
                    else Arrow(b,a*21.1f,Mark+.013f,z,5.1f,2.17f,dir,lent?c:0xFEFFFF);
                }
            }
            b.Finish();
        }
        private static void BuildDivider(Batch b,Snapshot s){
            b.Start();
            for(int i=-62;i<62;i++) {
                float x=i*1.6f;
                float za=s==null?0:Stage.Barrier(x,s),zb=s==null?0:Stage.Barrier(x+1.6f,s);
                int top=s==null ? 0xD7E0EC:Gold;
                int body=s==null?Gray:0xEFB121;
                b.Beam(x,za,x+1.6f,zb,.225f,1.05f,.27f,Slate);
                b.Beam(x+.024f,za,x+1.576f,zb,.51f,.78f,.54f,body);
                b.Beam(x+.024f,za,x+1.576f,zb,.92f,.51f,.55f,top);
                b.Beam(x+.08f,za,x+1.52f,zb,1.23f,.68f,.18f,top);
                float z=(za+zb)*.5f;
                b.Box(x+.36f,1.25f,z+(za-zb)*.26f,.26f,.19f,.7f,Charcoal);
                b.Box(x+.91f,1.25f,z,.22f,.19f,.7f,Charcoal);
                if(i%3==0)b.Box(x+1.28f,1.37f,Mathf.Lerp(za,zb,.8f),.21f,.13f,.43f,White);
            }
            b.Finish();
        }
        internal void Update(Snapshot s) {
            int mark=s.Split*10+s.Strip+1;
            if(mark!=lastPhase) { Direct(signals,s);lastPhase=mark; }
            if(chain.gameObject.activeSelf==s.Truck)chain.gameObject.SetActive(!s.Truck);
            if(wall.Root.gameObject.activeSelf!=s.Truck)wall.Root.gameObject.SetActive(s.Truck);
            if(!s.Truck){
                if(truck.Root.gameObject.activeSelf)truck.Root.gameObject.SetActive(false);
                if(flash.Root.gameObject.activeSelf)flash.Root.gameObject.SetActive(false);
                Pose(s);
                return;
            }
            float station=Stage.Front(s.Motion,s.Next==2);
            float pos=s.Phase==Step.Transfer ? station+500:s.Split;
            if(pos!=lastPosition){BuildDivider(wall,s);lastPosition=pos;}
            bool moving=s.Phase==Step.Transfer && Mathf.Abs(station)<94f;
            if(moving) {
                truck.Root.localPosition=new Vector3(station,Street,Stage.Lane(1,s.Strip));
                truck.Root.localRotation=Quaternion.Euler(0,s.Next==2?180:0,0);
                foreach(var axle in axles)axle.localRotation=Quaternion.Euler(0,0,-s.Motion*216f/.677f*Mathf.Rad2Deg);
                guides.localRotation=Quaternion.Euler(0,0,s.Strip==2?0f:180f);
                flash.Root.localPosition=truck.Root.localPosition;
                flash.Root.localRotation=truck.Root.localRotation;
            }
            if(truck.Root.gameObject.activeSelf!=moving)truck.Root.gameObject.SetActive(moving);
            bool blink=moving && s.Time%24<14;
            if(flash.Root.gameObject.activeSelf!=blink)flash.Root.gameObject.SetActive(blink);
        }
        public void Dispose(){
            foreach(var item in parts)item.Dispose();
            paint.Dispose();
            UnityEngine.Object.Destroy(root);
        }
    }
}
