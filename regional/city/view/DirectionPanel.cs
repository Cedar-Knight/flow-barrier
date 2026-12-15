using System;
using System.IO;
using ColossalFramework.UI;
using UnityEngine;

namespace TidalCity {
    internal sealed partial class RoadHud {
        // Rows 0..steps-1 are 256-tick windows. Row steps is the whole run.
        private int[,,] flows;
        private UILabel[,] directional;
        private UILabel notation;
        private int flowRow=-1;
        private int FilmOffset {get{return flows==null?0:137;}}
        private static string ShareText(int total,int near){
            if(total<8)return "—";
            return (100.0*near/total).ToString("F2",Host.Inv)+"%";
        }
        private void PrepareDirections(){
            string file=Host.FileAt("directions.csv");
            if(!File.Exists(file))return;
            if(!layer.Overview||scope==null)throw new Exception("Directions require a comparison");
            var raw=File.ReadAllLines(file);
            int steps=layer.steps;
            if(raw.Length!=2*(steps+1)+1)throw new Exception("Partial direction data");
            var summary=File.ReadAllLines(Host.FileAt("total.csv"));
            flows=new int[2,steps+1,6];
            for(int arm=0;arm<2;arm++){
                int[] previous=null;
                var expected=Array.ConvertAll(summary[arm+1].Split(','),int.Parse);
                for(int i=0;i<=steps;i++){
                    var r=Array.ConvertAll(raw[1+arm*(steps+1)+i].Split(','),int.Parse);
                    if(r.Length!=8||r[0]!=arm||r[1]!=(i+1)*128||
                       (i>0&&r[1]!=layer.times[arm*steps+i-1].tick))
                        throw new Exception("Direction clock");
                    for(int k=0;k<6;k++){
                        if(r[2+k]<0||r[2+k]>expected[5]||((k%2)==1&&r[2+k]>r[1+k]))throw new Exception("Direction count");
                        if(i>0)flows[arm,i-1,k]=previous[2+k]+r[2+k];
                        flows[arm,steps,k]+=r[2+k];
                    }
                    previous=r;
                }
                for(int k=0;k<2;k++)
                    if(flows[arm,steps,k]+flows[arm,steps,k+2]+flows[arm,steps,k+4]!=expected[5+k])
                        throw new Exception("Road direction partition");
            }
            panel.height=715+FilmOffset;
            Patch(new Color32(95,119,130,255),17,701,310,2);
            Text("近停占比",21,709,106,31,.86f,Muted);
            Text("未借道",128,709,89,31,.86f,Muted,true);
            Text("换向试验",220,709,104,31,.86f,Muted,true);
            directional=new UILabel[2,2];
            for(int d=0;d<2;d++){
                int y=739+d*30;
                Text(d==0?"增道方向":"减道方向",21,y,113,31,.92f,White);
                for(int arm=0;arm<2;arm++)
                    directional[d,arm]=Text("",115+107*arm,y,102,31,.92f,White,true);
            }
            notation=Text("",21,801,310,30,.75f,Muted);
#if !CITY_WATCH
            using(var w=new StreamWriter(Host.FileAt("direction-check.csv"))){
                w.WriteLine("arm,step,side,samples,near,label");
                for(int arm=0;arm<2;arm++)for(int i=0;i<=steps;i++)for(int d=0;d<2;d++){
                    int n=flows[arm,i,d*2],q=flows[arm,i,d*2+1];
                    w.WriteLine(arm+","+i+","+d+","+n+","+q+","+ShareText(n,q));
                }
            }
#endif
        }
        private void DisplayDirections(){
            if(flows==null)return;
            int i=layer.all?layer.steps:Index;
            if(i==flowRow)return;
            flowRow=i;
            for(int d=0;d<2;d++){
                for(int arm=0;arm<2;arm++){
                    int n=flows[arm,i,2*d],q=flows[arm,i,2*d+1];
                    directional[d,arm].text=ShareText(n,q);
                    if(arm==0||n<8||flows[0,i,d*2]<8)continue;
                    long delta=(long)q*flows[0,i,2*d]-(long)n*flows[0,i,2*d+1];
                    directional[d,1].textColor=delta>0?new Color32(255,185,145,255):
                        delta<0?new Color32(175,222,127,255):White;
                }
                if(flows[0,i,d*2]<8||flows[1,i,d*2]<8)directional[d,1].textColor=White;
            }
            int unknown=flows[0,i,4]+flows[1,i,4];
            notation.text=unknown==0?"试验道路   ·   少于 8 个样本留空":"未分方向样本   "+unknown+"    ·    少于 8 个留空";
            if(layer.all)Host.Log("Directional summary "+directional[0,0].text+" "+directional[0,1].text+
                " "+directional[1,0].text+" "+directional[1,1].text);
        }
    }
}
