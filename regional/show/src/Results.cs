using UnityEngine;
using System;

namespace TidalBarrier {
    public sealed partial class Host {
        private void Row(float x,float y,string title,string a,string b,bool strong=false){
            if(strong)Box(x-9,y,562,46,Panel2,7);
            Text(x,y,255,46,title,18,Paper,-1,strong);
            Text(x+271,y,110,46,a,21,Ice,1,strong,true);
            Text(x+424,y,109,46,b,21,Mint,1,strong,true);
        }
        private void Chart(float x,float y){
            Text(x,y,400,41,"入口待放行数",21,Paper,-1,true);
            int limit=Mathf.Max(5,Mathf.CeilToInt(Mathf.Max(s.Fixed.PeakQueue,s.Tidal.PeakQueue)/5f)*5);
            int length=Mathf.Clamp(s.Time/Stage.HistoryStep+1,1,Stage.HistoryCount);
            float w=440f/length;
            bool clear=s.Fixed.PeakQueue==0&&s.Tidal.PeakQueue==0;
            for(int k=0;k<=2;k++){
                Box(x+34,y+65+k*56,440,1,Stroke);
                Text(x-5,y+53+k*56,27,24,(limit*(2-k)/2f).ToString(Inv),14,Muted,1,false,true);
            }
            for(int i=0;i<length;i++){
                float a=s.FixedPeaks[i]*112f/limit,b=s.TidalPeaks[i]*112f/limit;
                float left=x+34+Mathf.Round(i*w),width=Mathf.Round((i+1)*w)-Mathf.Round(i*w);
                if(a<b){
                    Box(left,y+177-b,width+.1f,b,0x269E89);
                    Box(left,y+177-a,width+.1f,a,0x47759B);
                }else{
                    Box(left,y+177-a,width+.1f,a,0x47759B);
                    Box(left,y+177-b,width+.1f,b,0x269E89);
                }
                if(a>0)Box(left,y+177-a,width+.15f,2,Ice);
                if(b>0)Box(left,y+177-b,width+.15f,2,Mint);
            }
            if(clear){
                Box(x+34,y+174,440,4,Mint,2);
                Box(x+94,y+93,321,54,Panel,7);
                Text(x+94,y+93,321,54,"两组全程无待放行积压",19,Mint,0,true);
            }
            Text(x+34,y+181,130,25,"开始",14,Muted);
            Text(x+178,y+181,156,25,"每 32 帧峰值",14,Muted,0);
            Text(x+351,y+181,123,25,"全部驶出",14,Muted,1);
            Box(x+34,y+229,13,13,Ice,3);
            Text(x+59,y+214,145,41,"固定车道",17,Paper);
            Box(x+186,y+229,13,13,Mint,3);
            Text(x+210,y+214,200,41,"潮汐车道",17,Paper);
        }
        private void Results(){
            float x=mid-600,y=102+(screenH-102-727)*.5f;
            Box(0,101,screenW,screenH-101,Ink,0,.23f);
            Sheet(x,y,1200,727,22,.982f);
            Metrics a=s.Fixed,b=s.Tidal;
            double saving=(1-b.Mean/a.Mean)*100;
            bool flat=s.Switches==0;
            string main=flat?"本轮保持 2 + 2，未发生换向":
                "平均总耗时"+(saving>=0?"减少 ":"增加 ")+One(Math.Abs(saving))+"%";
            Text(x+42,y+25,950,39,Label(choice)+"    /    本轮实测    ·    每组完成 "+s.Count+" 趟",19,Muted);
            Text(x+40,y+66,1100,62,main,39,saving>=0||flat?Mint:Orange,-1,true);
            Text(x+42,y+130,1120,35,flat?"本轮两组都按固定配比通行。细小差异可能来自游戏调度。":
                "同一条车道先后两次换向。原方向 "+b.Original+" 趟，借道 "+b.Borrowed+" 趟，归还后 "+b.Restored+" 趟。",19,Paper);
            Box(x+42,y+181,1116,1,Stroke);
            float tx=x+49,ty=y+201;
            Text(tx,ty,269,36,"每趟耗时  /  模拟帧",17,Muted);
            Text(tx+235,ty,146,36,"固定 2 + 2",18,Ice,1,true);
            Text(tx+402,ty,131,36,"潮汐车道",18,Mint,1,true);
            Row(tx,ty+45,"请求至过线",One(a.Mean),One(b.Mean),true);
            Row(tx,ty+93,"入口等待",One(a.WaitMean),One(b.WaitMean));
            Row(tx,ty+141,"上路至过线",One(a.RoadMean),One(b.RoadMean));
            Row(tx,ty+189,"进城总耗时",One(a.InMean),One(b.InMean));
            Row(tx,ty+237,"出城总耗时",One(a.OutMean),One(b.OutMean));
            Row(tx,ty+285,"最多待放行（辆）",a.PeakQueue.ToString(),b.PeakQueue.ToString(),true);
            Box(x+642,ty+4,1,331,Stroke);
            Chart(x+675,ty);
            string note=flat?"放行后到车辆生成也计入入口等待。":"总耗时包含入口等待。";
            if(!flat&&a.Mean>b.Mean)
                note+=(a.WaitMean-b.WaitMean>a.RoadMean-b.RoadMean)?"节省主要来自入口。":"节省主要来自路上。";
            Text(x+674,ty+268,494,40,note,18,Paper);
            Text(x+674,ty+310,496,28,"专用试验路  ·  合成需求  ·  游戏内车辆运行",16,Muted);
            Box(x+42,y+568,1116,1,Stroke);
            Text(x+44,y+590,613,41,(s.Truck?"移栏车":"轮式分节护栏")+"   /   "+(s.EntryRule?"入口计数":"双断面协同")+(flat?"":"     封闭至开放  "+s.FirstTravel+"、"+s.LastTravel+" 帧"),17,Muted);
            Text(x+44,y+634,580,37,"配比按进城、出城显示。原始数据已保存到运行目录。",17,Muted);
            var next=choice==Demand.Morning?Demand.Evening:choice==Demand.Evening?Demand.Balanced:Demand.Morning;
            Click(x+662,y+608,227,65,Button.Replay,"重播本轮    R",0,20);
            Click(x+905,y+608,252,65,Button.Morning+(int)next,"试试"+Label(next),1,21);
        }
    }
}
