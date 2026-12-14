using UnityEngine;

namespace TidalBarrier {
    internal sealed partial class Corridor {
        private static void Wheel(Batch b,float x,int side) {
            float z=side*1.08f;
            const int n=20;
            const float h=0;
            for(int ring=0;ring<3;ring++) {
                float r=ring==0?.677f:ring==1?.42f:.24f;
                float depth=ring==0?.29f:ring==1?.318f:.354f;
                int color=ring==0?Rubber:ring==1?Gray:Steel;
                Vector3 face=new Vector3(x,h,z+side*depth);
                for(int k=0;k<n;k++) {
                    float a=k*2*Mathf.PI/n,c=(k+1)*2*Mathf.PI/n;
                    Vector3 v0=new Vector3(r*Mathf.Cos(a),r*Mathf.Sin(a),0),v1=new Vector3(r*Mathf.Cos(c),r*Mathf.Sin(c),0);
                    Vector3 dz=Vector3.forward*depth,p=new Vector3(x,h,z);
                    b.Face(p+v0-dz,p+v1-dz,p+v1+dz,p+v0+dz,ring==0?0x21252B:color);
                    b.Face(face,face+(side==1?v0:v1),face+(side==1?v1:v0),face,color);
                }
            }
            for(int i=0;i<6;i++) {
                float a=i*Mathf.PI/3;
                b.Box(x+.31f*Mathf.Cos(a),h+.31f*Mathf.Sin(a),z+.338f*side,.074f,.074f,.06f,White);
            }
        }
        private Transform RunningGear(){
            for(int i=0;i<4;i++){
                var wheels=Make("Axle",1,true,false);
                wheels.Root.SetParent(truck.Root,false);
                wheels.Root.localPosition=new Vector3((i<2?-1:1)*(i%2==0?5.65f:7.17f),.677f,0);
                Wheel(wheels,0,1);Wheel(wheels,0,-1);
                wheels.Box(0,0,0,.25f,.25f,2.09f,Steel);
                wheels.Finish();
                axles[i]=wheels.Root;
            }
            var rollers=Make("Guide rollers",1,true,false);
            rollers.Root.SetParent(truck.Root,false);
            rollers.Root.localPosition=new Vector3(0,1.31f,0);
            foreach(int side in new[]{-1,1})for(int i=-7;i<=7;i++) {
                float x=i*.54f,z=Stage.Pitch*(Stage.Ease01(.5f-x/16f)-.5f)+side*.59f;
                rollers.Box(x,0,z,.36f,.51f,.28f,Steel);
                rollers.Box(x,0,z,.12f,.79f,.15f,Orange);
                rollers.Box(x,0,z,.38f,.24f,.29f,Aluminum);
            }
            rollers.Finish();
            return rollers.Root;
        }
        // Twin cabs, high bridge chassis and an open passage for the barrier.
        // The lower lifting mechanism follows the same S-curve as the wall.
        private static void Machine(Batch b,Batch lamps) {
            b.Box(0,1.84f,0,16.54f,.43f,3.44f,Steel);
            b.Box(0,2.21f,0,16.5f,.53f,3.64f,Gold);
            b.Box(0,2.74f,0,9.7f,.6f,3.44f,Orange);
            b.Box(0,3.05f,0,9.45f,.12f,3.39f,Gold);
            b.Box(.35f,3.21f,0,5f,.25f,2.31f,Slate);
            for(int i=-8;i<9;i++)b.Box(.35f+i*.268f,3.364f,0,.123f,.077f,2.14f,Steel);
            foreach(int side in new[]{-1,1}) {
                float x=side*6.32f;
                b.Box(side*6.4f,1.24f,0,3.28f,.84f,1.61f,Slate);
                b.Box(side*6.4f,1.54f,0,3.71f,.22f,3.25f,Orange);
                b.Box(x,2.42f,0,3.4f,.55f,3.34f,Gold);
                b.Box(x,3.28f,0,3.23f,1.28f,3.13f,Glass);
                b.Box(x,3.99f,0,3.52f,.2f,3.52f,Gold);
                b.Box(x,4.12f,0,1.6f,.16f,1.73f,Aluminum);
                b.Box(x,4.21f,0,.8f,.04f,1.27f,Steel);
                b.Box(x+1.62f*side,3.3f,0,.1f,1.28f,.10f,Steel);
                b.Box(side*8.24f,1.86f,0,.31f,.51f,3.02f,Charcoal);
                b.Box(side*8.28f,2.23f,0,.12f,.25f,1.61f,Steel);
                for(int i=-1;i<=1;i++)b.Box(side*8.352f,2.23f+i*.072f,0,.04f,.039f,1.47f,Rubber);
                foreach(int s in new[]{-1,1}) {
                    b.Box(x+1.59f*side,3.29f,1.55f*s,.17f,1.41f,.16f,Gold);
                    b.Box(x-1.55f*side,3.29f,1.52f*s,.26f,1.4f,.22f,Gold);
                    b.Box(x-.45f*side,3.29f,1.58f*s,.1f,1.4f,.1f,Steel);
                    b.Box(x,2.67f,1.65f*s,3.29f,.095f,.13f,White);
                    b.Box(x+.84f*side,4.13f,s*1.15f,.48f,.105f,.45f,Steel);
                    b.Box(x+.84f*side,4.27f,s*1.15f,.41f,.24f,.38f,Orange);
                    lamps.Box(x+.84f*side,4.31f,s*1.15f,.43f,.27f,.43f,0xFFDD61);
                    b.Box(x+1.2f*side,3.55f,1.74f*s,.07f,.09f,.53f,Charcoal);
                    b.Box(x+1.19f*side,3.36f,1.94f*s,.21f,.43f,.18f,Charcoal);
                    b.Box(side*8.409f,1.94f,s*1.17f,.08f,.22f,.45f,side==1?White:Red);
                    b.Box(side*8.41f,1.71f,s*1.17f,.074f,.10f,.4f,Orange);
                }
                b.Box(0,2.67f,1.77f*side,9.41f,.41f,.17f,Charcoal);
                for(int i=-6;i<=6;i++)b.Cuboid(new Vector3(.692f*i,2.68f,side*1.88f),
                    Vector3.right*.157f,new Vector3(.13f,.199f,0),Vector3.forward*.025f,Gold);
                b.Box(0,3.48f,side*1.59f,9.2f,.083f,.077f,Steel);
                for(int i=-4;i<=4;i++)b.Box(i*1.11f,3.29f,side*1.59f,.07f,.4f,.064f,Steel);
                for(int i=-3;i<4;i++)b.Box(i*1.22f,1.78f,side*1.76f,.75f,.13f,.08f,White);
                b.Box(side*3.65f,3.25f,.32f,1.49f,.31f,1.79f,Aluminum);
                b.Box(side*3.65f,3.43f,.32f,1.18f,.06f,1.57f,Steel);
                for(int i=-2;i<=2;i++)b.Box(side*3.65f+i*.20f,3.48f,.32f,.1f,.059f,1.48f,Gray);
            }
            b.Finish();lamps.Finish();
        }
    }
}
