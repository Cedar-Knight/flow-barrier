#if CITY_FILM
using System;
using System.Collections.Generic;
using UnityEngine;
using TidalBarrier;

namespace TidalCity {
    // One reusable mesh for each part. Local X follows the street, Z is
    // transverse. The roller assemblies and diodes fit inside the swept guard.
    internal sealed class Divider : IDisposable {
        private const int N=Articulation.Count,S=Articulation.Steps;
        private readonly Articulation motion=Articulation.Table;
        private readonly Vector3[] joints=new Vector3[N+1];
        private readonly Transform[] beams=new Transform[N],spindles=new Transform[N+1],
            bogies=new Transform[N+1],lamps=new Transform[N+1];
        private readonly Transform body;
        private readonly Paint paint;
        private readonly List<Batch> parts=new List<Batch>();
        private readonly float[,] roll=new float[S+1,N+1];
        private readonly float[,] steer=new float[S+1,N+1];
        internal readonly Alignment site;
        private float last=-1;
        private int pattern=-2;
        internal float residual;
        internal Transform Beam(int k){return beams[k];}
        internal Vector3 At(int k){return joints[k];}
        private Batch New(string name,bool shadow=true,Transform parent=null){
            var piece=new Batch(name,parent==null?body:parent,paint,shadow,false);
            parts.Add(piece);return piece;
        }
        private Transform Copy(Batch template,int k){
            if(k==0)return template.Root;
            var child=(GameObject)UnityEngine.Object.Instantiate(template.Root.gameObject);
            child.transform.SetParent(body,false);
            return child.transform;
        }
        private Batch Frame(){
            const int edge=0x465460,galvanized=0x9FAFAF,porcelain=0xE3E7E3,saffron=0xFFC335;
            var m=New("Tidal / link");
            m.Box(0,.286f,0,1.86f,.152f,.215f,edge);
            m.Box(0,.395f,0,1.89f,.076f,.193f,galvanized);
            m.Box(0,.591f,0,1.855f,.326f,.118f,porcelain);
            m.Box(0,.785f,0,1.86f,.095f,.178f,galvanized);
            m.Box(0,.872f,0,1.86f,.086f,.195f,porcelain);
            for(int side=-1;side<=1;side+=2){
                m.Box(.84f*side,.594f,0,.040f,.324f,.151f,edge);
                m.Box(.75f*side,.60f,0,.074f,.265f,.138f,galvanized);
                for(int k=-2;k<=2;k++){
                    float x=.284f*k;
                    m.Cuboid(new Vector3(x,.585f,side*.062f),Vector3.right*.062f,
                        new Vector3(-side*.077f,.129f,0),Vector3.forward*.003f,saffron);
                }
            }
            m.Finish();
            var cats=New("Tidal / reflective tabs",false,m.Root);
            cats.Box(-.49f,.917f,0,.835f,.011f,.179f,0xF6A822);
            cats.Box(.49f,.917f,0,.807f,.011f,.178f,0xF4F1DB);
            cats.Box(0,.334f,0,.38f,.034f,.217f,0xF0AD34);
            cats.Finish();
            return m;
        }
        private Batch Coupling(){
            var m=New("Tidal / pin and geared hub");
            m.Box(0,.232f,0,.19f,.092f,.18f,0x34414B);
            m.Box(0,.55f,0,.113f,.59f,.13f,0x566875);
            m.Box(0,.822f,0,.145f,.122f,.154f,0xD6D8D5);
            m.Box(0,.89f,0,.165f,.053f,.179f,0x404D55);
            m.Box(0,.948f,0,.115f,.073f,.124f,0xDD7B19);
            m.Finish();return m;
        }
        private static Vector3 Ring(float a,float x,float r){
            return new Vector3(x,Mathf.Cos(a)*r,Mathf.Sin(a)*r);
        }
        private Batch Roller(){
            var m=New("Tidal / transverse tyre");
            const int cuts=16;
            const float radius=(float)Articulation.Tire;
            for(int k=0;k<cuts;k++){
                float a=k*2*Mathf.PI/cuts,b=(k+1)*2*Mathf.PI/cuts;
                var x=Vector3.right*.052f;
                var v=Ring(a,0,radius);var w=Ring(b,0,radius);
                m.Face(v-x,w-x,w+x,v+x,0x282F32);
                for(int side=-1;side<=1;side+=2){
                    var A=(side<0?w:v);var B=(side<0?v:w);
                    var q=side*x;
                    m.Face(A+q,B+q,.59f*B+q,.59f*A+q,0x22282B);
                    m.Face(.59f*A+q,.59f*B+q,q,q,k%4==0?0x748793:0xBEC9CB);
                }
            }
            m.Finish();return m;
        }
        internal Divider(Street street){
            site=new Alignment(street);
            body=new GameObject("Tidal / reversible separator").transform;
            paint=new Paint();
            var beam=Frame();var hub=Coupling();var wheel=Roller();
            var beacon=New("Tidal / warning light",false);
            beacon.Box(0,.987f,0,.153f,.124f,.158f,0xFFBE2D);
            beacon.Box(0,1.053f,0,.117f,.019f,.133f,0xFFF5BD);
            beacon.Finish();
            for(int i=0;i<=N;i++){
                if(i<N)beams[i]=Copy(beam,i);
                spindles[i]=Copy(hub,i);
                bogies[i]=Copy(wheel,i);
                if(i%4==0)lamps[i]=Copy(beacon,i);
                for(int k=1;k<=S;k++){
                    double dx=motion.X[k,i]-motion.X[k-1,i],dz=motion.Z[k,i]-motion.Z[k-1,i];
                    roll[k,i]=roll[k-1,i]+(float)(Math.Sqrt(dx*dx+dz*dz)/Articulation.Tire*Mathf.Rad2Deg);
                    steer[k,i]=(float)Math.Atan2(dx,dz)*Mathf.Rad2Deg;
                }
            }
            Show(0,false,0);
        }
        internal void Show(float pose,bool closed,int tick){
            int pulse=closed?tick/12%2:-1;
            if(pose!=last){
                int a=(int)pose,b=Math.Min(a+1,S);float k=pose-a;
                for(int i=0;i<=N;i++){
                    var pos=Vector3.Lerp(site.Pin(a,i),site.Pin(b,i),k);
                    joints[i]=pos;
                    spindles[i].position=pos;
                    if(lamps[i]!=null)lamps[i].position=pos;
                    bogies[i].position=pos+Vector3.up*(float)Articulation.Tire;
                    float yaw=Mathf.Lerp(steer[a,i],steer[b,i],k)+(site.sign<0?180f:0f);
                    float angle=Mathf.Lerp(roll[a,i],roll[b,i],k);
                    bogies[i].rotation=Quaternion.AngleAxis(yaw,Vector3.up)*Quaternion.AngleAxis(angle,Vector3.right);
                }
                residual=0;
                for(int i=0;i<N;i++){
                    var axis=joints[i+1]-joints[i];
                    if(!(Mathf.Abs(axis.magnitude-2)<.001f))throw new Exception("Visible joint separation");
                    beams[i].position=(joints[i+1]+joints[i])*.5f;
                    var home=site.sign<0?Quaternion.AngleAxis(180f,Vector3.up):Quaternion.identity;
                    beams[i].rotation=Quaternion.FromToRotation(Vector3.right*site.sign,axis)*home;
                    var half=beams[i].right;
                    residual=Mathf.Max(residual,(beams[i].position+half-joints[i+1]).magnitude);
                    residual=Mathf.Max(residual,(beams[i].position-half-joints[i]).magnitude);
                }
                if(!(residual<.001f))throw new Exception("Rendered link alignment");
                last=pose;
            }
            if(pulse!=pattern){
                for(int i=0;i<=N;i+=4)lamps[i].gameObject.SetActive(pulse==i/4%2);
                pattern=pulse;
            }
        }
        public void Dispose(){
            UnityEngine.Object.Destroy(body.gameObject);
            foreach(var part in parts)part.Dispose();
            paint.Dispose();
        }
    }
}
#endif
