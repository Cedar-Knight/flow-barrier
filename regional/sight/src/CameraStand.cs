using UnityEngine;

namespace TidalSight {
    internal sealed partial class Corridor {
        private readonly Transform[] columns=new Transform[Profile.Multiple];

        private void BuildColumns(){
            for(int j=0;j<columns.Length;j++){
                var unit=Make("Median camera "+(j+1),1,true,false);
                columns[j]=unit.Root;
                // The independent optical centre is just in front of the housing.
                unit.Box(-.38f,1.12f,0,.88f,.34f,.74f,Steel);
                unit.Box(-.38f,1.33f,0,.62f,.09f,.61f,Gold);
                Pin(unit,-.38f,2.06f,0,.181f,1.44f,Slate,16);
                Pin(unit,-.38f,5.88f,0,.092f,6.24f,Aluminum,16);
                for(int band=0;band<4;band++)
                    Pin(unit,-.38f,1.63f+band*.27f,0,.19f,.123f,band%2==0?Gold:White);
                Pin(unit,-.38f,8.81f,0,.148f,.38f,Slate,16);
                float y=OpticalPipe.Mount;
                unit.Box(-.37f,y+.12f,0,.71f,.38f,.41f,White);
                unit.Box(-.044f,y+.065f,0,.105f,.326f,.35f,Charcoal);
                unit.Box(.025f,y+.041f,0,.069f,.196f,.219f,Glass);
                unit.Box(-.23f,y+.335f,0,.92f,.088f,.5f,White);
                unit.Box(-.38f,y+.115f,.211f,.47f,.084f,.027f,Aqua);
                unit.Box(-.38f,y+.115f,-.211f,.47f,.084f,.027f,Aqua);
                unit.Finish();
            }
        }
        private void Columns(Snapshot s){
            for(int i=0;i<columns.Length;i++){
                bool active=!s.Truck&&i<Profile.Count(s.SingleCamera);
                if(active!=columns[i].gameObject.activeSelf)columns[i].gameObject.SetActive(active);
                if(!active)continue;
                float x=Profile.At(s.SingleCamera,i);
                columns[i].localPosition=new Vector3(x,0,Stage.Middle(1)+MedianView.Lateral(x,s));
            }
        }
    }
}
