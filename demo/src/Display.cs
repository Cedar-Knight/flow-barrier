using UnityEngine;

namespace TidalShow {
    public sealed partial class Host {
        private Corridor world;
        private bool wide;
        private void InitDisplay(){
            world=new Corridor();
            InitHud();
        }
        private void ReleaseDisplay(){
            if(world!=null)world.Dispose();
            ReleaseHud();
        }
        private void FrameDisplay(Snapshot sample){
            // Park the model in a cutaway pose on the title page. No trip has
            // been requested yet and the controller still owns the initial 2+2.
            if(home){
                bool evening=choice==Demand.Evening;
                world.Update(new Snapshot{Phase=Step.Transfer,Motion=.5f,Split=2,Next=evening?1:3,
                                          Strip=evening?1:2,Time=12});
            }else world.Update(sample);
            if(!hide){Cursor.visible=true;Cursor.lockState=CursorLockMode.None;}
            Aim(sample);
        }
        private struct Shot {
            internal float x,z,yaw,pitch,distance;
            internal Shot(float a,float b,float c,float d,float e) {x=a;z=b;yaw=c;pitch=d;distance=e;}
            internal Shot Blend(Shot to,float t) {
                t=Stage.Ease01(t);
                return new Shot(Mathf.Lerp(x,to.x,t),Mathf.Lerp(z,to.z,t),Mathf.Lerp(yaw,to.yaw,t),
                    Mathf.Lerp(pitch,to.pitch,t),Mathf.Lerp(distance,to.distance,t));
            }
        }
        private void Aim(Snapshot sample){
            float middle=Stage.Middle(1);
            Shot panorama=new Shot(0,0,0,61,162), focus=new Shot(0,middle,0,60,118);
            Shot selected=panorama;
            int since=sample.LastOpen<0?-1:sample.Time-sample.LastOpen;
            bool move=sample.Phase==Step.Transfer;
            bool handling=move || sample.Phase==Step.Drain || sample.Phase==Step.Check;
            wide=false;
            if(home){
                selected=new Shot(-6,middle+5,-42,24,43);
            }else if(Complete){
                selected=new Shot(0,-8,28,36,137);
            }else if(lens==1||Changing){
                wide=true;
            }else if(handling){
                bool returning=sample.Next==2;
                float factor=returning?-1:1;
                float z=Stage.Lane(1,sample.Strip);
                if(sample.Phase==Step.Drain) {
                    selected=panorama.Blend(new Shot(-9f*factor,z,-4f*factor,56,121),(sample.Time-sample.Closed)/115f);
                }else if(move){
                    float f=sample.Motion;
                    float x=Mathf.Clamp(Stage.Front(f,returning)+factor*4.1f,-64,64);
                    var first=new Shot(-9*factor,z,-4*factor,56,121);
                    bool high=returning&&lens==0;
                    var at=new Shot(x,z,high?19f:-27f,high?62:43,high?60:36);
                    var end=new Shot(x,z,high?9f:-49f,high?51:24,high?54:31);
                    var tracking=at.Blend(end,(f-.30f)/.41f);
                    selected=first.Blend(tracking,f/.18f).Blend(focus,(f-.785f)/.215f);
                }else selected=focus;
            }else if(lens==2){
                float sign=sample.Profile==Demand.Evening?-1:1;
                selected=new Shot(0,middle,sign*56,21,51);
            }else if(sample.Split!=2 && since>=0 && since<830){
                float sign=sample.Split==3?1:-1;
                float f=Mathf.Clamp01((since-105f)/725);
                var cars=new Shot(sign*(-20+40*f),middle,sign*65,16,52);
                selected=focus.Blend(cars,f/.27f).Blend(panorama,(f-.68f)/.32f);
            }else if(sample.Switches>0 && since>=0 && since<130){
                selected=focus.Blend(panorama,since/130f);
            }else wide=true;
            float ratio=(Screen.width/(float)Screen.height)/(16f/9f);
            float zoom=selected.distance/Mathf.Min(1,ratio);
            cameraRig.SetOverrideModeOn(Stage.Origin+new Vector3(selected.x,0,selected.z),
                new Vector2(selected.yaw,selected.pitch),zoom);
        }
    }
}
