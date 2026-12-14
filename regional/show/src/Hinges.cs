using System;
using UnityEngine;

namespace TidalBarrier {
    internal sealed partial class Corridor {
        // Repeated parts share immutable meshes and one colour atlas. Only the rigid
        // transforms change at runtime. Local X follows the road, Z is transverse.
        private Transform chain;
        private Transform[] links,pins,pods,sleeves,beacons,casters,rollers;
        private Transform[] statusLamps;
        private int lastFrame=-1,lastBase=-1,lastGoal=-1;
        private static Transform Group(string label,Transform parent) {
            var t=new GameObject(label).transform;
            t.SetParent(parent,false);
            return t;
        }
        private Batch Piece(string label,Transform parent,bool lit=true) {
            var mesh=new Batch(label,parent,paint,lit,false);
            parts.Add(mesh);return mesh;
        }
        private static Transform Copy(Transform prototype,Transform parent){
            var obj=(GameObject)UnityEngine.Object.Instantiate(prototype.gameObject);
            obj.transform.SetParent(parent,false);
            return obj.transform;
        }
        private static void Pin(Batch mesh,float x,float y,float z,float radius,float height,int color,int sides=12) {
            Vector3 bottom=new Vector3(x,y-height*.5f,z),top=bottom+Vector3.up*height;
            for(int i=0;i<sides;i++){
                float a=i*2*Mathf.PI/sides,b=(i+1)*2*Mathf.PI/sides;
                var p=new Vector3(Mathf.Cos(a),0,Mathf.Sin(a))*radius;
                var q=new Vector3(Mathf.Cos(b),0,Mathf.Sin(b))*radius;
                mesh.Face(bottom+p,top+p,top+q,bottom+q,color);
                mesh.Face(top,top+q,top+p,top,color);
                mesh.Face(bottom,bottom+p,bottom+q,bottom,Paint.Shade(color,72));
            }
        }

        private Transform Segment(int pattern){
            var b=Piece("Two metre shield",chain);
            b.Box(0,.245f,0,1.78f,.19f,.85f,Charcoal);
            b.Box(0,.395f,0,1.78f,.19f,.83f,0x83909D);
            b.Box(0,.527f,0,1.77f,.105f,.76f,Gold);
            b.Box(0,.695f,0,1.78f,.28f,.59f,0xF4AE24);
            b.Box(0,.915f,0,1.79f,.22f,.53f,Gold);
            b.Box(0,1.125f,0,1.80f,.25f,.59f,0xFCBB26);
            b.Box(0,1.272f,0,1.78f,.055f,.61f,0xFFE992);
            for(int side=-1;side<=1;side+=2){
                b.Box(.0f,.618f,side*.301f,1.60f,.078f,.026f,0xFFEFC6);
                b.Box(.0f,.902f,side*.279f,1.63f,.066f,.037f,0xC67A18);
                b.Box(.0f,1.145f,side*.307f,1.65f,.055f,.035f,Charcoal);
                b.Box(.58f*side,1.15f,side*.336f,.36f,.086f,.026f,side==1?0xFF6736:0xFFF5D9);
                b.Box(.0f,.153f,side*.259f,.64f,.089f,.115f,Rubber);
                // Hinge knuckles interleave vertically with the next module.
                b.Box(.922f*side,side>0?.6f:.93f,0,.19f,.18f,.31f,Steel);
                b.Box(side*.72f,1.305f,0,.125f,.027f,.57f,Steel);
            }
            if(pattern==0) {
                for(int i=-1;i<2;i++)
                    b.Cuboid(new Vector3(i*.375f,1.305f,0),Vector3.right*.098f,
                             Vector3.up*.025f,new Vector3(.155f,0,.30f),Charcoal);
            }else{
                b.Box(0,1.312f,0,.52f,.052f,.31f,0xD28D1F);
                b.Box(0,1.346f,0,.36f,.026f,.21f,White);
            }
            b.Finish();return b.Root;
        }
        private Transform Hinge(){
            var b=Piece("Hinge and locking collar",chain);
            Pin(b,0,.72f,0,.124f,1.03f,Steel);
            Pin(b,0,.294f,0,.158f,.18f,Slate);
            Pin(b,0,.8f,0,.143f,.35f,Aluminum);
            Pin(b,0,1.201f,0,.157f,.112f,Charcoal);
            Pin(b,0,1.29f,0,.098f,.075f,Aluminum,8);
            Pin(b,0,1.34f,0,.054f,.031f,Steel,6);
            b.Finish();return b.Root;
        }

        // Horizontal drive wheel. Its axle follows local X after the bogie is steered.
        private static void DriveTire(Batch b) {
            const int n=24;
            for(int k=0;k<n;k++){
                float a=k*2*Mathf.PI/n,c=(k+1)*2*Mathf.PI/n;
                Vector3 p=new Vector3(0,Mathf.Cos(a),Mathf.Sin(a)),q=new Vector3(0,Mathf.Cos(c),Mathf.Sin(c));
                for(int j=0;j<3;j++){
                    float r=j==0?(float)Articulation.Tire:j==1?.189f:.082f;
                    float depth=j==0?.105f:j==1?.113f:.13f;
                    Vector3 end=Vector3.right*depth,u=p*r,v=q*r;
                    int color=j==0?Rubber:j==1?Aluminum:Steel;
                    b.Face(u-end,v-end,v+end,u+end,j==0&&k%2==0?0x414851:color);
                    b.Face(end,u+end,v+end,end,color);
                    b.Face(-end,v-end,u-end,-end,color);
                }
                if(k%4==0){
                    Vector3 bolt=p*.138f;
                    b.Box(.119f,bolt.y,bolt.z,.037f,.034f,.034f,Charcoal);
                    b.Box(-.119f,bolt.y,bolt.z,.037f,.034f,.034f,Charcoal);
                }
            }
            b.Box(0,.296f,0,.22f,.06f,.06f,0xF8D35E);
            b.Finish();
        }

        private void Carriage(int end,int sign){
            var pod=Group(sign<0?"West drive unit":"East drive unit",chain);
            pods[end]=pod;
            var b=Piece("Powered carriage",pod);
            b.Box(0,.728f,0,4.58f,.225f,1.24f,Slate);
            b.Box(0,.865f,0,4.53f,.108f,1.33f,Orange);
            b.Box(0,1.084f,0,4.48f,.373f,1.23f,Gold);
            b.Box(0,1.30f,0,4.36f,.117f,1.32f,Charcoal);
            b.Box(.1f*sign,1.572f,0,2.67f,.54f,1.205f,0xFFC328);
            b.Box(.1f*sign,1.877f,0,2.77f,.107f,1.267f,Gold);
            b.Box(.36f*sign,1.967f,0,1.63f,.10f,.968f,Slate);
            b.Box(.36f*sign,2.026f,0,1.50f,.05f,.876f,Steel);
            for(int i=-4;i<=4;i++)b.Box(.36f*sign+i*.151f,2.062f,0,.074f,.034f,.79f,Charcoal);
            b.Box(-1.71f*sign,1.496f,0,.74f,.3f,1.11f,0xC67A18);
            b.Box(-1.71f*sign,1.684f,0,.66f,.102f,1.05f,Gold);
            b.Box(1.862f*sign,1.466f,0,.68f,.229f,1.03f,Aluminum);
            b.Box(1.862f*sign,1.60f,0,.55f,.075f,.87f,Steel);
            b.Box(-2.32f*sign,.72f,0,.444f,.38f,.488f,Steel);
            b.Box(2.31f*sign,.72f,0,.47f,.38f,.50f,Steel);
            b.Box(0,.39f,0,1.445f,.544f,1.10f,0x313B47);
            for(int side=-1;side<=1;side+=2){
                b.Box(.0f,1.071f,.626f*side,4.18f,.087f,.03f,White);
                b.Box(.0f,.415f,.571f*side,1.21f,.316f,.062f,Steel);
                b.Box(-.476f*sign,1.595f,.627f*side,1.14f,.35f,.066f,Slate);
                for(int i=-3;i<=3;i++){
                    b.Box(-.476f*sign+i*.132f,1.59f,.666f*side,.068f,.27f,.039f,Charcoal);
                    b.Cuboid(new Vector3(.293f*i,.975f,.665f*side),Vector3.right*.066f,
                             new Vector3(.091f*side,.131f,0),Vector3.forward*.022f,Charcoal);
                }
                b.Box(.662f*sign,1.59f,.63f*side,.72f,.244f,.058f,Charcoal);
                b.Box(.631f*sign,1.61f,.667f*side,.51f,.077f,.032f,Aqua);
                b.Box(2.06f*side,1.04f,0,.27f,.239f,1.287f,Steel);
                b.Box(2.146f*side,1.049f,0,.22f,.144f,1.306f,White);
                b.Box(1.55f*side,.678f,0,1.313f,.111f,1.45f,Steel);
                b.Box(1.55f*side,.79f,0,1.408f,.12f,1.358f,Gold);
                Pin(b,-.845f*sign,1.987f,side*.368f,.13f,.158f,Charcoal);
                Pin(b,-.845f*sign,2.121f,side*.368f,.11f,.211f,Orange);
            }
            b.Finish();
            var beacon=Piece("Drive status beacon",pod,false);
            for(int h=-1;h<=1;h+=2){
                Pin(beacon,-.845f*sign,2.139f,h*.368f,.115f,.217f,0xFFFF7F);
                beacon.Box(1.54f*sign,1.13f,h*.646f,.51f,.129f,.052f,0xFFF5AD);
            }
            beacon.Finish();beacons[end]=beacon.Root;
            for(int wheel=0;wheel<2;wheel++){
                int k=end*2+wheel;
                var axle=Group("Independent steering",pod);
                casters[k]=axle;
                axle.localPosition=new Vector3((wheel*2-1)*1.555f,(float)Articulation.Tire,0);
                var hub=Piece("Motor axle",axle,false);
                hub.Box(0,0,0,.907f,.11f,.11f,Steel);
                hub.Box(0,.154f,0,.32f,.314f,.29f,0x717C89);
                hub.Finish();
                for(int j=0;j<2;j++){
                    var tire=Piece("Traction tire",axle,false);
                    DriveTire(tire);
                    tire.Root.localPosition=new Vector3((j*2-1)*.385f,0,0);
                    rollers[2*k+j]=tire.Root;
                }
            }
            var bushing=Piece("Sliding end overlap",chain);
            bushing.Box(12.95f*sign,.405f,0,26f,.69f,.77f,Steel);
            bushing.Box(12.95f*sign,.953f,0,26f,.426f,.658f,Gold);
            bushing.Box(12.95f*sign,1.232f,0,26f,.13f,.50f,Charcoal);
            for(int i=0;i<16;i++)bushing.Box((.25f+i*1.60f)*sign,1.328f,0,.32f,.084f,.61f,White);
            bushing.Finish();sleeves[end]=bushing.Root;
        }

        private void BuildSpine(){
            chain=Group("Tidal 2 / articulated divider",root.transform);
            chain.localPosition=new Vector3(0,Street,Stage.Middle(1));
            const int n=Articulation.Count;
            links=new Transform[n];pins=new Transform[n+1];
            statusLamps=new Transform[n/4];
            links[0]=Segment(0);
            links[1]=Segment(1);
            for(int i=2;i<n;i++)links[i]=Copy(links[i%3==0?0:1],chain);
            pins[0]=Hinge();
            for(int i=1;i<=n;i++)pins[i]=Copy(pins[0],chain);
            var lamp=Piece("Alignment lights",chain,false);
            lamp.Box(0,1.353f,0,.238f,.082f,.735f,0xFFCB49);
            lamp.Box(0,1.41f,0,.122f,.046f,.51f,0xFFF546);
            lamp.Finish();
            statusLamps[0]=lamp.Root;
            for(int i=1;i<statusLamps.Length;i++)statusLamps[i]=Copy(lamp.Root,chain);
            pods=new Transform[2];beacons=new Transform[2];sleeves=new Transform[2];
            casters=new Transform[4];rollers=new Transform[8];
            Carriage(0,-1);Carriage(1,1);
        }

        private void Pose(Snapshot s){
            int n=Articulation.Count,step=s.DriveFrame;
            bool active=s.Phase==Step.Transfer||s.Phase==Step.Check;
            int sign=active?s.Next-s.Split:0;
            float origin=Stage.Median(s.Split);
            if(!active)step=0;
            var a=Articulation.Table;
            if(step!=lastFrame||lastBase!=s.Split||lastGoal!=s.Next){
                lastFrame=step;lastBase=s.Split;lastGoal=s.Next;
                Vector3 previous=Vector3.zero;
                for(int i=0;i<=n;i++){
                    Vector3 p=new Vector3((float)a.X[step,i],0,origin+sign*(float)a.Z[step,i]);
                    pins[i].localPosition=p;
                    if(i>0){
                        var d=p-previous;
                        var part=links[i-1];
                        part.localPosition=(previous+p)*.5f;
                        part.localRotation=Quaternion.Euler(0,-Mathf.Atan2(d.z,d.x)*Mathf.Rad2Deg,0);
                        if(i%4==2){
                            var light=statusLamps[i/4];
                            light.localPosition=part.localPosition;
                            light.localRotation=part.localRotation;
                        }
                    }
                    previous=p;
                }
                for(int side=0;side<2;side++){
                    int outward=2*side-1;
                    var p=pins[side*n].localPosition;
                    pods[side].localPosition=p+Vector3.right*(2.44f*outward);
                    sleeves[side].localPosition=p+Vector3.right*(4.75f*outward);
                    float steer=(float)a.Steer[step]*outward*sign;
                    for(int j=0;j<2;j++){
                        int axle=side*2+j;
                        casters[axle].localRotation=Quaternion.Euler(0,steer*Mathf.Rad2Deg,0);
                        for(int h=0;h<2;h++){
                            var tire=rollers[2*axle+h];
                            float rotation=sign*(float)a.Roll[step]-steer*tire.localPosition.x/(float)Articulation.Tire;
                            tire.localRotation=Quaternion.Euler(rotation*Mathf.Rad2Deg,0,0);
                        }
                    }
                }
            }
            bool blink=s.Strip>=0&&s.Time%22<14;
            foreach(var b in beacons)if(b.gameObject.activeSelf!=blink)b.gameObject.SetActive(blink);
            for(int i=0;i<statusLamps.Length;i++){
                var lamp=statusLamps[i].gameObject;
                bool on=blink;
                if(active){
                    float dz=(float)a.Z[step,i*4+2];
                    on=dz>.16f&&dz<4.84f || blink&&s.Phase==Step.Check;
                }
                if(lamp.activeSelf!=on)lamp.SetActive(on);
            }
        }
    }
}
