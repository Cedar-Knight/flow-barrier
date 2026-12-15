using System;
using System.IO;
using System.Collections.Generic;
using ColossalFramework.UI;
using UnityEngine;

namespace TidalCity {
    internal sealed partial class RoadLayer {
        internal readonly int[] groups=new int[3];
        internal void Classify(short delta){
            if(delta==MissingChange)return;
            ++groups[delta<0?0:delta==0?1:2];
        }
    }
    internal sealed partial class RoadHud {
        private List<UIComponent> distribution;
        private bool HasBars {get{return distribution!=null;}}
        private void CreateDistribution(int y){
            if(!File.Exists(Host.FileAt("breakdown.txt")))return;
            if(!layer.Overview||scope==null)throw new Exception("Distribution needs comparison data");
            distribution=new List<UIComponent>();
            var n=layer.groups;int den=n[0]+n[1]+n[2];
            if(den<1||den>layer.count)throw new Exception("No common observations");
            var colour=new[]{new Color32(151,195,114,255),new Color32(207,223,234,255),new Color32(216,94,86,255)};
            string[] names={"近停下降","持平","近停上升"};
            distribution.Add(Patch(new Color32(32,41,47,255),366,y+8,1054,96));
            distribution.Add(Patch(new Color32(14,21,25,255),368,y+53,1050,23));
            int used=0,start=0;
            for(int j=0;j<3;j++){
                used+=n[j];
                int finish=(int)Math.Round(1040.0*used/den);
                if(finish>start)distribution.Add(Patch(colour[j],373+start,y+58,finish-start,13));
                var value=Text(names[j]+"   "+n[j].ToString("N0",Host.Inv),373+347*j,y+10,345,38,1.02f,White);
                value.textAlignment=UIHorizontalAlignment.Center;
                distribution.Add(value);
                start=finish;
            }
            Host.Log("Overview split "+n[0]+" "+n[1]+" "+n[2]+" excluded "+(layer.count-den));
        }
        private void ShowDistribution(){
            if(!HasBars)return;
            bool show=layer.all&&layer.Changes;
            foreach(var c in distribution)c.isVisible=show;
            played.isVisible=!show;
            shareLabel.text=layer.Changes?"近停占比差（百分点）":"近乎静止样本占比";
            studyLabel.text=layer.Changes?"路段差（百分点）":"试验路段  ·  近停占比";
            if(layer.Changes){
                low.text="−25 以下";high.text="+25 以上";
                keyLabel.text="样本不足   ·   绿色下降   红色上升";
                var change=(layer.Current.Share-layer.MatchedControl.Share)*100;
                stops.text=change.ToString("+0.00;-0.00;0.00",Host.Inv);
            }
            if(layer.all){
                jump.text="借道时段";
                if(show){
                    int skip=layer.count-layer.groups[0]-layer.groups[1]-layer.groups[2];
                    clockNote.text="按图例精度   ·   "+skip+" 条样本不足";
                }
            }
        }
    }
}
