using System;
using System.IO;
using ColossalFramework.UI;
using UnityEngine;

namespace TidalCity {
    internal sealed partial class RoadLayer {
        private Summary[] total;
        private short[][] whole;
        private int both;
        internal bool Overview{get{return total!=null;}}
        internal bool all;
        internal int SetSize{get{return all?total[0].tick/8:32;}}
        internal double WholeRoadChange;
        private short[] Use{get{return all?whole[Side]:map[selected];}}
        private void Totals(){
            if(!File.Exists(Host.FileAt("overview.json")))return;
            if(trial==null)throw new Exception("Expected an intervention comparison");
            var summary=File.ReadAllLines(Host.FileAt("total.csv"));
            var links=File.ReadAllLines(Host.FileAt("link_counts.csv"));
            if(summary.Length!=3||links.Length!=count*2+1)throw new Exception("Missing whole-run values");
            whole=new short[3][];total=new Summary[2];
            var local=new double[2];
            for(int j=0;j<2;j++){
                int[] s=Array.ConvertAll(summary[j+1].Split(','),int.Parse);
                var last=times[(j+1)*steps-1];
                if(s.Length!=10||s[0]!=j||s[1]!=last.tick||s[2]!=last.frame||s[1]%256!=0||
                   s[3]<1||s[4]<0||s[4]>s[3]||s[5]<1||s[5]>s[3]||s[6]<0||s[6]>s[5])
                    throw new Exception("Whole-run input");
                // Each alternate historical window contributes once.
                long readings=0,stopped=0;
                for(int i=0;i<steps;i+=2){
                    var r=times[j*steps+i];
                    if(r.tick!=256*(i/2+1))throw new Exception("Disjoint window error");
                    readings+=r.readings;stopped+=r.standing;
                }
                if(readings!=s[3]||stopped!=s[4])throw new Exception("Whole-run city totals disagree");
                local[j]=100.0*s[6]/s[5];
                var colors=whole[j]=new short[count];
                int observed=0,mapped=0,standing=0;
                for(int i=0;i<count;i++){
                    int[] f=Array.ConvertAll(links[j*count+i+1].Split(','),int.Parse);
                    if(f.Length!=7||f[0]!=j||f[1]!=roads[i].id||f[2]<0||f[3]<0||f[3]>f[2]||
                        f[4]>f[2]||f[5]>s[1]/256||f[4]<0||f[5]<0)throw new Exception("Whole-run segment order");
                    int value=f[2]>=128&&f[4]>=4&&f[5]>=4?(int)Math.Round(1000.0*f[3]/f[2]):-1;
                    if(f[6]!=value)throw new Exception("Unexpected historical color");
                    if(value>=0)observed++;
                    colors[i]=(short)value;
                    mapped+=f[2];standing+=f[3];
                }
                if(mapped!=s[7]||standing!=s[8]||observed!=s[9])throw new Exception("Whole-run map totals");
                total[j]=new Summary {run=j,tick=s[1],frame=s[2],readings=s[3],standing=s[4],
                    located=mapped,mapStanding=standing,observed=observed};
            }
            WholeRoadChange=local[1]-local[0];
            whole[2]=new short[count];
            using(var f=new BinaryWriter(File.Open(Host.FileAt("whole.bin"),FileMode.CreateNew))){
                for(int i=0;i<count;i++){
                    int a=whole[0][i],b=whole[1][i];
                    short value=(a<0||b<0)?MissingChange:(short)(b-a);
                    if(value!=MissingChange)both++;
                    Classify(value);
                    whole[2][i]=value;f.Write(value);
                }
            }
            Host.Log("Overview checked links="+count+" common="+both+" ticks="+total[0].tick);
        }
    }

    internal sealed partial class RoadHud {
        private UIButton scope;
        private UILabel scopeTitle,clockNote;
        private void ModeButton(){
            if(!layer.Overview)return;
            panel.height=715;
            scope=Button("全程汇总",17,650,310,ToggleOverview);
        }
        private void ToggleOverview(){
            playing=false;
            layer.all=!layer.all;
            Select(layer.Side,Index,layer.detail);
        }
        private void Increment(int n){
            layer.all=false;
            Select(layer.Side,Index+n,layer.detail);
        }
        private void DrawMode(){
            if(scope==null)return;
            scope.text=layer.all?"返回分时回放":"查看全程汇总";
            scopeTitle.text=layer.all?"单路脚本试验  ·  包含封口与归还":"单路脚本试验  ·  过去 256 帧";
            clockNote.text=layer.all?"底图已暂停  ·  全程样本只统计一次":"底图已暂停  ·  每 128 帧更新着色";
            ShowDistribution();
            DisplayDirections();
            if(!layer.all)return;
            var n=layer.Current.tick.ToString("N0",Host.Inv);
            stamp.text="全程   "+n+" 帧";
            cursor.text=layer.Side==0?"全程   ·   未借道":layer.Side==1?"全程   ·   换向试验":"全程   ·   试验减未借道";
            progress.text="试验帧   1 – "+n;
            difference.text="试验道路近停差   "+layer.WholeRoadChange.ToString("+0.00;-0.00;0.00",Host.Inv)+" 个百分点";
            transport.text="从头播放";jump.text=HasBars?"借道时段":"分时回放";
            played.width=1040f;
        }
        internal void TestOverview(){
            if(scope==null)return;
            int before=Index;
            scope.SimulateClick();
            if(!layer.all||layer.Current.tick!=layer.times[layer.steps-1].tick)throw new Exception("Overview clock");
            change.SimulateClick();
            if(!layer.Changes||layer.Observed<1||!layer.all)throw new Exception("Overview difference");
            scope.SimulateClick();
            if(layer.all||Index!=before||!layer.Changes)throw new Exception("Return to time window");
            if(HasBars){
                Select(2,0,layer.detail);scope.SimulateClick();jump.SimulateClick();
                if(Index!=layer.anchor)throw new Exception("Loan shortcut lost");
                Host.Log("Overview loan shortcut "+layer.Current.tick);
            }else{scope.SimulateClick();jump.SimulateClick();}
            if(layer.all||Index!=before)throw new Exception("Cannot exit whole-run mode");
            scope.SimulateClick();transport.SimulateClick();
            if(layer.all||Index!=0||!playing)throw new Exception("Restart from summary");
            transport.SimulateClick();
            Select(0,before,false);scope.SimulateClick();
            if(!layer.all||playing||Index!=before)throw new Exception("Overview reset");
            Host.Log("Overview controls OK clock lock start modes");
        }
    }
}
