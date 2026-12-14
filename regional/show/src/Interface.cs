using UnityEngine;

namespace TidalBarrier {
    public sealed partial class Host {
        private void Welcome(){
            float x=edge+50,y=(screenH-612)/2f;
            Sheet(x,y,518,612,21,.965f);
            Brand(x+38,y+28,false);
            Text(x+209,y+29,266,38,"CITIES: SKYLINES   /   02",15,Muted,1,true,true);
            Box(x+38,y+89,442,1,Stroke);
            Text(x+37,y+101,432,76,"潮汐车道",50,Paper,-1,true);
            Text(x+39,y+184,444,38,"同一批车流，两条路同步对照。",23,Paper);
            Text(x+39,y+227,446,31,"上方固定双向各两车道，下方按需借道。",19,Muted);
            Text(x+39,y+259,446,31,"看清场、移栏、换向，再看车道如何归还。",19,Muted);
            Profiles(x+38,y+307,142);
            Click(x+38,y+362,217,43,Button.Drive,truck?"M    移栏车":"M    轮式分节护栏",0,18);
            Click(x+263,y+362,217,43,Button.Rule,entryRule?"L    入口计数":"L    双断面协同",0,18);
            string line=choice==Demand.Balanced?"双向需求接近，观察是否会误切换":
                        choice==Demand.Morning?"进城车流向右，观察 2 + 2 变为 3 + 1":"出城车流向左，观察 2 + 2 变为 1 + 3";
            Text(x+39,y+419,444,45,line,18,Mint);
            bool ready=run.ReadyForPlay;
            Click(x+38,y+473,442,62,Button.Play,ready?"开始演示     Space":"正在检查试验路",1,23,!ready);
            Text(x+39,y+548,440,37,"约 1 分钟  ·  专用场景  ·  不读写玩家城市",16,Muted,0);
            Click(edge+1424,28,118,45,Button.Exit,"退出   Esc");
            Sheet(edge+1174,screenH-85,368,55,12);
            Text(edge+1174,screenH-85,368,55,truck?"移栏车预览    /    尚未开始计时":"分节护栏预览    /    尚未开始计时",18,Muted,0);
        }
        private void Header(){
            Sheet(edge,22,1542,73,14);
            Brand(edge+23,38,false);
            Click(edge+169,37,168,42,Button.Drive,truck?"M   移栏车":"M   分节护栏",0,17,!Complete);
            Click(edge+748,37,93,42,Button.Rule,entryRule?"L  入口":"L  协同",0,17,!Complete);
            Profiles(edge+348,37,125);
            if(!Complete){
                int applied=Changing?3:pace==0?s.SpeedHint:pace;
                string speed=pace==0?"自动速度  "+applied+" 档":pace==1?"慢速  1 档":"快速  3 档";
                Click(edge+852,37,149,42,Button.Speed,speed,0,17,Changing);
                Click(edge+1012,37,143,42,Button.Camera,lens==0?"自动镜头":lens==1?"全景对照":"近景跟随",0,17);
                Click(edge+1166,37,107,42,Button.Hide,"隐藏   H",0,17);
                Click(edge+1284,37,109,42,Button.Replay,"重播   R",0,17,Changing);
            }else{
                Text(edge+850,37,524,42,"可切换护栏、控制方式和高峰方向",17,Muted,1);
            }
            Click(edge+1404,37,117,42,Button.Exit,"退出   Esc",0,17);
        }
        private void Question(){
            Box(0,0,screenW,screenH,0x020913,0,.60f);
            float x=mid-255,y=screenH/2f-121;
            Sheet(x,y,510,242,20,1);
            Text(x+31,y+18,455,57,"退出本次演示？",27,Paper,-1,true);
            Text(x+32,y+75,450,32,"将关闭这次启动的游戏，不保存试验城市。",18,Muted);
            Text(x+32,y+106,450,32,"已完成的实验数据仍保留在本机。",18,Muted);
            Click(x+32,y+161,211,51,Button.Exit,"返回   Esc",0,19,false,null,true);
            Click(x+257,y+161,221,51,Button.Leave,"退出   Enter",2,19,false,null,true);
        }
        private void Board(float x,float y,bool fixedRoad){
            var m=fixedRoad?s.Fixed:s.Tidal;
            int accent=fixedRoad?Ice:Mint;
            string allocation=!fixedRoad && s.Strip>=0?"封闭 1 道":Split(m.Split);
            Sheet(x,y,wide?886:504,48,10,.95f);
            Box(x+14,y+13,5,22,accent,2);
            Text(x+31,y,51,48,fixedRoad?"固定":"潮汐",19,accent,-1,true);
            Text(x+85,y,88,48,allocation,17,Paper);
            Box(x+168,y+11,1,26,Stroke);
            Text(x+184,y,70,48,"待放行",16,Muted);
            Text(x+244,y,44,47,m.Waiting.ToString(),23,Paper,0,true,true);
            int max=Mathf.Max(40,Mathf.Max(s.Fixed.PeakQueue,s.Tidal.PeakQueue));
            if(wide){
                // Each filled cell is one queued request outside the road. No
                // fictitious waiting vehicles are drawn in the traffic scene.
                float w=448f/max;
                for(int i=0;i<max;i++){
                    float at=x+300+i*w;
                    bool held=i<m.Waiting;
                    Box(at,y+(held?16:20),w-3,held?16:8,held?accent:Stroke);
                }
            }else{
                Box(x+296,y+20,76,8,Stroke,3);
                Box(x+296,y+20,76*m.Waiting/(float)max,8,accent,3);
            }
            float offset=wide?382:0;
            Text(x+392+offset,y,55,48,"过线",16,Muted);
            Text(x+433+offset,y,53,47,m.Passed.ToString(),23,Paper,1,true,true);
        }
        private static string Vote(int wanted){return wanted==1?"3+1":wanted==-1?"1+3":"2+2";}
        private void Live(){
            if(!Changing&&s.Round>0){
                if(wide){
                    float d=screenH/900f;
                    Board(edge+45,screenH*.5f-269*d,true);
                    Board(edge+45,screenH*.5f-36*d,false);
                }else{
                    Board(edge+1038,111,true);
                    Board(edge+1038,164,false);
                }
            }
            float y=screenH-154;
            Sheet(edge,y,1542,131,15,.969f);
            if(Changing){
                Text(edge+32,y+15,1200,48,"正在准备"+Label(choice),26,Paper,-1,true);
                Text(edge+32,y+64,1260,42,"停止新车进入，等现有车辆驶离并恢复双向各两车道。",18,Muted);
                return;
            }
            int accent=Mint;
            string title,note;
            bool back=s.Next==2&&s.Split!=2;
            if(s.Phase==Step.Drain){
                accent=Coral;
                title=back?"高峰结束，关闭借道入口":"暂停放行，等待清空";
                note=s.NoScan?"清空信号中断。护栏保持静止，等待重新确认。":
                    s.Occupants==0?"连续两帧独立复核车道是否清空。":"待换车道还剩 "+s.Occupants+" 辆车，全部驶离后才移栏。";
            }else if(s.Phase==Step.Transfer){
                accent=Orange;
                title=(back?"移回隔离栏":"移动隔离栏")+"    "+Mathf.FloorToInt(s.Motion*100)+"%";
                note=s.Truck?"车道已清空，红叉表示封闭。黄色移栏车正逐节移动隔离栏。":
                    (s.Motion<.35f?"两端驱动轮横移，铰接护栏依次跟随。红叉表示封闭。":
                    "68 节护栏保持连接。两端先到位，中间逐节跟进。");
            }else if(s.Phase==Step.Check){
                accent=Orange;
                title="路段已换向，复查中";
                note="原有 3 段路已反向。确认方向和车道占用后再开放。";
            }else if(s.Profile==Demand.Balanced){
                title="均衡需求，保持 2 + 2";
                note="双向车流接近，继续观察是否需要借道。";
            }else if(s.Split!=2){
                title=s.Split==3?"进城开放三车道":"出城开放三车道";
                note="彩色箭头标出新增方向。已有 "+s.Tidal.Borrowed+" 辆车获准借道。";
            }else if(s.Switches>0){
                title="已恢复双向各两车道";
                note="车道已归还，正在等待最后一批车辆驶出。";
            }else{
                title=s.Time<Stage.Rise?"双向各两车道":"观察高峰车流";
                note=wide?"每个亮格代表一辆等待放行的车。两组的出行请求一致。":
                          "两组的出行请求一致。待放行数是入口外的排队请求数。";
            }
            Text(edge+30,y+13,620,51,(paused?"已暂停  /  ":"")+title,27,accent,-1,true);
            Text(edge+31,y+64,618,50,note,18,Paper);
            Box(edge+655,y+22,1,87,Stroke);
            int step=s.Switches>=2?5:s.Strip>=0&&s.Next==2?4:s.Switches==1?3:
                     s.Phase==Step.Transfer||s.Phase==Step.Check?2:s.Phase==Step.Drain?1:0;
            float bar=edge+685;
            if(s.Profile!=Demand.Balanced){
                string[] captions={"观察","清空","移栏","借道","归还","复原"};
                for(int i=0;i<6;i++){
                    int c=i==step?accent:i<step?Paper:Muted;
                    Text(bar+i*96,y+17,85,34,captions[i],17,c,0,i==step);
                    Box(bar+i*96,y+56,85,5,i==step?accent:i<step?Mint:Stroke,2);
                }
            }else{
                Text(bar,y+13,551,40,"两组已完成的共同进度",18,Paper);
                Box(bar,y+56,565,5,Stroke,2);
                Box(bar,y+56,565*Mathf.Min(s.Fixed.Done,s.Tidal.Done)/(float)Mathf.Max(1,s.Count),5,Mint,2);
            }
            string measure=s.EntryRule?"近 512 帧    进城  "+s.RecentIn+"    /    出城  "+s.RecentOut+"        每组已发出  "+s.Fixed.Arrived+" / "+s.Count:
                (s.Seen?"近 128 帧   进 / 出   ·   西侧   "+s.WestIn+" / "+s.WestOut+"   提议 "+Vote(s.West)+"   ·   东侧   "+s.EastIn+" / "+s.EastOut+"   提议 "+Vote(s.East):"正在采集东西两侧的进城和出城车流");
            Text(bar,y+71,600,40,measure,16,Muted);
            Click(edge+1292,y+34,220,64,Button.Play,paused?"继续    Space":"暂停    Space",1,20,false,paused?playIcon:pauseIcon);
        }
    }
}
