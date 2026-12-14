"""Reuse the frozen TidalBarrier road, safety and drawing implementation.

This creates a private build tree. It never writes to the show or demo sources.
Every contextual edit is checked. The previous decision path is removed.
"""
from pathlib import Path
import json
import hashlib
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SOURCE=HERE.parent/'show'/'src'
DEST=ROOT/'build/regional/sight/generated'


def replace(text,a,b,n=1):
    if text.count(a)!=n:raise ValueError('Unexpected template count for '+a+' ('+str(text.count(a))+')')
    return text.replace(a,b)


def between(text,left,right,value):
    if text.count(left)!=1:raise ValueError(left)
    start=text.index(left)
    end=text.index(right,start+len(left))
    return text[:start]+value+text[end:]


def base(name,body):
    body=body.replace('TidalBarrier','TidalSight').replace('Tidal Barrier','Tidal Sight')
    body=body.replace('entryRule','singleCamera').replace('EntryRule','SingleCamera')
    body=body.replace('TIDAL_BARRIER','TIDAL_SIGHT')
    body=body.replace('singleCamera?"Entry":"Pair"','Profile.Name(singleCamera)')
    if name=='Assembly':
        body=replace(body,'2.0.0.0','3.0.0.0',2)
    elif name=='Host':
        body=replace(body,'TidalSight.v2','TidalSight.v3')
        body=replace(body,'Tidal 2 / 自主移栏','Tidal 3 / 有限相机')
        body=replace(body,'从主菜单的选项或专用启动器进入潮汐车道演示。Reversible lane demonstration.',
                          '请使用视觉演示启动器。Median cameras and a movable barrier.')
        body=replace(body,'Tidal 2 / articulated barrier','Tidal 3 / camera trial')
        body=between(body,'#if SHOW_TEST\n            if(File.Exists(Path.Combine(folder,"test-menu.txt"))','            Activate(folder,false);','')
    elif name=='Stage':
        body=replace(body,'internal int RecentIn,RecentOut,Closed','internal int Closed')
        body=replace(body,'internal int Round,Time,Split','internal int StartFrame,Round,Time,Split')
    elif name=='RoadRun':
        body=replace(body,'        private Detectors detectors;\n','')
        body=replace(body,'        private int countIn,countOut;\n','')
        body=replace(body,'            detectors=new Detectors();','            BeginOptics();')
        body=replace(body,'countIn=countOut=0;','')
        body=replace(body,'Detectors.Interval+"\\n");','Interval+"\\n");')
        body=replace(body,'"stations.csv"','"reference.csv"')
        body=replace(body,'t,station,direction,width,inbound,outbound,speed_ratio,occupancy,stopped','t,trip,d,x,z')
        body=replace(body,'t,width,west,east,proposal,west_pressure,east_pressure',
             't,w_at,e_at,w_valid,w_vote,w_streak,w_f,w_b,w_room_f,w_room_b,w_conf,e_valid,e_vote,e_streak,e_f,e_b,e_room_f,e_room_b,e_conf,m1_at,m2_at,m3_at')
        body=replace(body,'frame,recent_in,recent_out,in_queue,out_queue,current,target','frame,width,moving,usable,policy,target,source')
        # New closures require a fresh ballot after opening. Mid-transfer
        # readings may not schedule a second closure on the next game tick.
        body=replace(body,'if(a.close<0 && a.current!=a.target) {',
                         'if(a.close<0 && a.current!=a.target && (cancel||time%Interval==0)) {')
        body=between(body,'            detectors.Close(','            if(cancel)a.target=2;', '            OpticalStep(a);\n')
        body=between(body,'            s.West=detectors.','            s.MinClearance=', '            Status(s);\n')
        body=replace(body,'RecentIn=a.Recent(time+1,0),RecentOut=a.Recent(time+1,1),','')
        if 'detectors' in body or 'Recent(' in body or '.Choose(' in body:raise ValueError('Old control path')
    elif name=='Traffic':
        body=replace(body,'System.Random(3917+start+31*d)','System.Random(ArrivalSeed.Value+start+31*d)')
        body=between(body,'            public int Recent(','            public Metrics Inspect()', '')
        body=between(body,'                        float beforeX=','                        // Conservative swept',
                     '                        ScorePosition(t,tr.idx,tr.d,x,pos.z-Stage.Origin.z-Stage.Middle(1));\n')
    elif name=='Corridor':
        body=replace(body,'            BuildSpine();','            BuildSpine();\n            BuildColumns();')
        body=replace(body,'            int mark=s.Split','            Columns(s);\n            int mark=s.Split')
    elif name=='Presentation':
        body=replace(body,'            run=new RoadRun();','            SetupOptics();\n            run=new RoadRun(optics);')
        body=replace(body,'truck=options[1]=="Truck";singleCamera=options[2]=="Entry";','truck=false;singleCamera=options[2]=="Vision1";')
        body=replace(body,'            InitDisplay();','            else singleCamera=true;\n            InitDisplay();')
        body=replace(body,'if(Changing||!run.ReadyForPlay)return;','if(Changing||!run.ReadyForPlay||!optics.Ready)return;')
        body=replace(body,'            choice=mode;','            displayed=0;choice=mode;')
        body=replace(body,'            if(key==Button.Drive||key==Button.Rule){',
                   '            if(key==Button.Drive){picture=!picture;return;}\n            if(key==Button.Rule){')
        body=replace(body,'if(key==Button.Drive)truck=!truck;else singleCamera=!singleCamera;','singleCamera=!singleCamera;')
        body=replace(body,'if(Input.GetKeyDown(KeyCode.C)||Input.GetKeyDown(KeyCode.Tab))Press(Button.Camera);',
                    'if(Input.GetKeyDown(KeyCode.C))Press(Button.Camera);\n            if(Input.GetKeyDown(KeyCode.Z))Enlarge();\n            if(Input.GetKeyDown(KeyCode.Tab))displayed=(displayed+1)%Profile.Multiple;')
        body=replace(body,'pace=pace==0?1:pace==1?3:0','pace=pace==2?0:2')
        body=replace(body,'int speed=Changing?3:pace>0?pace:s.SpeedHint;','int speed=Changing?2:pace==2?2:1;')
        body=replace(body,'            FrameDisplay(s);','            FrameDisplay(s);\n            Mounts(!Changing&&!stop);')
        body=replace(body,'            ReleaseDisplay();','            CloseOptics();\n            ReleaseDisplay();')
    elif name=='Interface':
        body=replace(body,'CITIES: SKYLINES   /   02','CITIES: SKYLINES   /   03')
        body=replace(body,'"潮汐车道",50','"潮汐车道  /  视觉",43')
        body=replace(body,'同一批车流，两条路同步对照。','中央相机，同时看两个方向。')
        body=replace(body,'看清场、移栏、换向，再看车道如何归还。','用画面判断需求，单独确认车道清空。')
        body=replace(body,'truck?"M    移栏车":"M    轮式分节护栏"','picture?"M    画中画开":"M    画中画关"')
        body=replace(body,'singleCamera?"L    入口计数":"L    双断面协同"','singleCamera?"L    单镜头":Profile.Multiple==5?"L    五镜头协同":"L    双镜头协同"')
        body=replace(body,'bool ready=run.ReadyForPlay;','bool ready=run.ReadyForPlay&&optics.Ready;')
        body=replace(body,'正在检查试验路','正在检查相机和试验路')
        body=replace(body,'约 1 分钟  ·  专用场景  ·  不读写玩家城市','M 画中画  ·  Z 放大  ·  Tab 镜位  ·  C 视角')
        body=replace(body,'truck?"M   移栏车":"M   分节护栏",0,17,!Complete','picture?"M   画中画开":"M   画中画关",0,17')
        body=replace(body,'singleCamera?"L  入口":"L  协同"','singleCamera?"L  单镜":Profile.Multiple==5?"L  五镜":"L  双镜"')
        body=replace(body,'int applied=Changing?3:pace==0?s.SpeedHint:pace;','int applied=Changing||pace==2?2:1;')
        body=between(body,'                string speed=','                Click(edge+852',
            '                string speed=applied==1?"V   常速  1 档":"V   快速  2 档";\n')
        body=replace(body,'高峰结束，关闭借道入口','准备归还，关闭借道入口')
        body=replace(body,'车道已归还，正在等待最后一批车辆驶出。','车道已归还，继续观察两侧车流。')
        body=replace(body,'可切换护栏、控制方式和高峰方向','可切换镜头数和高峰方向')
        body=replace(body,'}else if(s.Profile==Demand.Balanced){','}else if(s.Profile==Demand.Balanced&&s.Split==2){')
        body=between(body,'            string measure=s.SingleCamera?','            Text(bar,y+71',
            '            string measure=s.Strip>=0?"已锁定目标  "+s.Next+" + "+(4-s.Next)+"   ·   等待联锁复核":\n'
            '                !s.Seen?"采样不足，保持当前配比":s.SingleCamera?\n'
            '                "决策时计数    进城  "+s.WestIn+"    /    出城  "+s.WestOut+"      提议  "+Vote(s.West):\n'
            '                "端点计数    西  "+s.WestIn+" / "+s.WestOut+"      东  "+s.EastIn+" / "+s.EastOut+"     进 / 出";\n')
    elif name=='HudPaint':
        body=replace(body,'                        else Live();','                        else {Live();Viewfinder();}')
    elif name=='Results':
        body=replace(body,'s.SingleCamera?"入口计数":"双断面协同"','s.SingleCamera?"单镜头":Profile.Multiple==5?"五镜头协同":"双镜头协同"')
        body=replace(body,'同一条车道先后两次换向。','本轮换向 "+s.Switches+" 次。')
    return body


def compose():
    DEST.mkdir(parents=True,exist_ok=True)
    original={}
    generated={}
    for path in sorted(SOURCE.glob('*.cs')):
        if path.stem in ('Entry','Detectors'):continue
        original[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
        text=base(path.stem,path.read_text(encoding='utf8'))
        target=DEST/path.name
        target.write_text(text,encoding='utf8',newline='\n')
        generated[path.name]=hashlib.sha256(target.read_bytes()).hexdigest()
    if set(p.name for p in DEST.glob('*.cs'))!=set(generated):raise ValueError('Unexpected source')
    (DEST/'manifest.json').write_text(json.dumps(dict(base=original,built=generated),indent=2)+'\n',encoding='ascii',newline='\n')


if __name__=='__main__':compose()
