using System;
using UnityEngine;

namespace TidalSight {
    public sealed partial class Host {
        private OpticalPipe optics;
        private MedianView[] views;
        private bool picture=true,large;
        private int displayed;
        private Texture2D image;
        private Preview shown;
        private void SetupOptics(){
            Profile.Read();
            views=new MedianView[Profile.Multiple];
            optics=new OpticalPipe();
            for(int i=0;i<views.Length;i++){
                var holder=new GameObject("Tidal / finite field "+i);
                var eye=holder.AddComponent<MedianView>();views[i]=eye;
                eye.Setup(cameraRig.m_camera,optics,i);
            }
            image=new Texture2D(640,360,TextureFormat.RGB24,false);
        }
        private void Mounts(bool running){
            if(optics.Error!=null)throw new Exception(optics.Error);
            if(!optics.Ready&&Time.realtimeSinceStartup-loadedAt>90)throw new Exception("The camera worker did not start");
            for(int i=0;i<views.Length;i++)views[i].Aim(s,running);
        }
        private void CloseOptics(){
            if(views!=null)foreach(var view in views)if(view!=null){view.Close();Destroy(view.gameObject);}
            if(optics!=null)optics.Dispose();
            if(image!=null)Destroy(image);
        }
        private static float LineY(float z){
            float pitch=Mathf.Deg2Rad*OpticalPipe.Pitch;
            float fy=180f/Mathf.Tan(Mathf.Deg2Rad*OpticalPipe.Fov*.5f);
            float h=OpticalPipe.Mount;
            return 180+fy*(h*Mathf.Cos(pitch)-z*Mathf.Sin(pitch))/(h*Mathf.Sin(pitch)+z*Mathf.Cos(pitch));
        }
        private void Enlarge(){
            if(home||Changing||Complete)return;
            large=!(picture&&large);picture=true;
        }
        private void Viewfinder(){
            if(!picture||!Painting||s.Round==0||Changing)return;
            int site=s.SingleCamera?0:displayed;
            var p=optics.Image(s.Round,site);
            float w=large?(wide?552f:640f):352f,h=w*9/16;
            float x=wide?edge+1507-w:edge+23,y=112;
            Sheet(x,y,w+24,h+84,14,.984f);
            string label=Profile.Caption(s.SingleCamera,site);
            Text(x+13,y+3,185,33,label+(s.SingleCamera?"":"   ·   Tab"),17,Paper,-1,true);
            if(large)Text(x+177,y+3,w-337,33,"Z  缩小   /   M  隐藏",16,Muted,0);
            bool ok=p!=null&&p.Total.Valid(s.Time);
            string stateLabel=p==null?"连接中":p.Total.Values[17]<0?"画面中断":(ok?"实况":"采样中")+"   "+p.Total.Values[17].ToString("F0",Inv)+" ms";
            Text(x+159,y+3,w-148,33,stateLabel,16,ok?Mint:Orange,1,true);
            float left=x+12,top=y+40;
            Box(left,top,w,h,0x06141F);
            if(p==null)return;
            if(shown!=p){
                image.LoadRawTextureData(p.Rgb);image.Apply(false);shown=p;
            }
            GUI.color=Color.white;
            GUI.DrawTexture(new Rect(left,top,w,h),image);
            float ratio=w/640f;
            for(int j=0;j<2;j++){
                float yc=top+LineY(j==0?20:30)*ratio;
                int c=j==0?Mint:Orange;
                for(float t=1;t<w-8;t+=13)Box(left+t,yc,8,2,c,0,.90f);
                Box(left+w-49,yc-11,48,22,Ink,4,.90f);
                Text(left+w-49,yc-12,48,24,j==0?"20 m":"30 m",14,c,0,true,true);
            }
            for(int k=0;k<p.Rects.Length;k+=5){
                var v=p.Rects;
                float ax=left+v[k]*ratio,ay=top+v[k+1]*ratio;
                float bw=(v[k+2]-v[k])*ratio,bh=(v[k+3]-v[k+1])*ratio;
                if(bw<6||bh<6)continue;
                int c=v[k+4]>.55f?Mint:Orange;
                float d=Mathf.Min(9f,Mathf.Min(bw,bh)*.33f);
                for(int j=0;j<4;j++){
                    float px=ax+(j%2)*bw,py=ay+(j/2)*bh;
                    Box(px-(j%2)*d,py-(j/2)*2,d,2,c);
                    Box(px-(j%2)*2,py-(j/2)*d,2,d,c);
                }
            }
            Text(x+13,top+h+3,234,36,"进城  "+p.Total.Crossed(0)+"     出城  "+p.Total.Crossed(1)+"     / 128 帧",16,Paper);
            Text(x+233,top+h+3,w-220,36,"横移  "+Math.Abs(p.Offset).ToString("F1",Inv)+" m",16,Mint,1);
            if(large)Text(x+220,top+h+3,w-385,36,"两线依次通过才计数",16,Muted,0);
        }
    }
}
