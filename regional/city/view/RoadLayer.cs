using System;
using System.Collections.Generic;
using System.IO;
using System.Globalization;
using ColossalFramework;
using UnityEngine;
using Bezier=ColossalFramework.Math.Bezier3;

namespace TidalCity {
    // Read-only traffic layer. The live city's traffic buffers are never
    // overwritten with historical observations.
    internal sealed partial class RoadLayer : TrafficLayer {
        public struct Summary {
            public int run,tick,frame,residents,readings,standing,located,mapStanding,observed,empty,sparse;
            public float Share{get{return standing/(float)readings;}}
        }
        private struct Road {
            public int id;
            public Bezier curve;
            public float width;
            public Bounds bounds;
        }
        internal readonly Summary[] times;
        private readonly Road[] roads;
        private readonly short[][] map;
        private readonly int[] comparable;
        private const short MissingChange=short.MinValue;
        internal readonly int count,steps,anchor;
        internal readonly int[] trial;
        internal readonly int[] intervention;
        internal readonly int[] focus;
        internal readonly Vector3 left,right;
        internal readonly float length;
        internal readonly int[] focusSegments;
        private readonly List<Vector3> district=new List<Vector3>();
        internal readonly Color selectedColor=new Color32(63,196,239,255);
        internal readonly Color clear,busy,blocked,unknown;
        internal bool enabled,detail,screened;
        internal int selected,drawn,rounds,frame;
        // Immutable map sampled by EndOverlay, before the user can scrub.
        private short[] painted;
        internal uint PaintSignature(){
            if(painted==null||painted.Length!=count)throw new Exception("Missing drawn layer");
            uint h=2166136261u;
            unchecked{
                foreach(short value in painted)h=(h^(ushort)value)*16777619u;
            }
            return h;
        }
        internal int Sides{get{return trial==null?2:3;}}
        internal int Side{get{return selected/steps;}}
        internal bool Changes{get{return Side==2;}}
        internal Summary Current{get{return all?total[Changes?1:Side]:times[Changes?selected-steps:selected];}}
        internal Summary MatchedControl{get{return all?total[0]:times[selected%steps];}}
        internal int Observed{get{return Changes?(all?both:comparable[selected%steps]):Current.observed;}}
        private static float F(string s){return float.Parse(s,Host.Inv);}
        private static Vector3 Read(string[] f,int k){return new Vector3(F(f[k]),F(f[k+1]),F(f[k+2]));}
        internal RoadLayer(){
            var lines=File.ReadAllLines(Host.FileAt("roads.csv"));
            count=lines.Length-1;
            var unique=new HashSet<ushort>();
            var net=Singleton<NetManager>.instance;
            roads=new Road[count];
            for(int i=0;i<count;i++){
                var f=lines[i+1].Split(',');
                var id=ushort.Parse(f[0]);
                if(!unique.Add(id))throw new Exception("Duplicate rendered link");
                var s=net.m_segments.m_buffer[id];
                if(s.m_startNode!=ushort.Parse(f[1])||s.m_endNode!=ushort.Parse(f[2])||
                   (s.m_flags&(NetSegment.Flags.Created|NetSegment.Flags.Deleted))!=NetSegment.Flags.Created||
                   ((s.m_flags&NetSegment.Flags.Invert)!=0)!=(f[10]=="1"))throw new Exception("Road mismatch "+id);
                Bezier b=new Bezier();
                b.a=net.m_nodes.m_buffer[s.m_startNode].m_position;
                b.d=net.m_nodes.m_buffer[s.m_endNode].m_position;
                if((b.a-Read(f,3)).magnitude>.05f||(b.d-Read(f,6)).magnitude>.05f||
                   Math.Abs(s.m_averageLength-F(f[9]))>.2f)throw new Exception("Road geometry mismatch "+id);
                bool smoothA=(net.m_nodes.m_buffer[s.m_startNode].m_flags&NetNode.Flags.Middle)!=0;
                bool smoothD=(net.m_nodes.m_buffer[s.m_endNode].m_flags&NetNode.Flags.Middle)!=0;
                NetSegment.CalculateMiddlePoints(b.a,s.m_startDirection,b.d,s.m_endDirection,smoothA,smoothD,out b.b,out b.c);
                roads[i]=new Road{id=id,curve=b,width=Mathf.Clamp(s.Info.m_halfWidth*1.15f,6f,23f),bounds=s.m_bounds};
                // Keep the entire built-up street network inside the usable
                // rectangle. Outbound motorways can extend beyond the viewport.
                if(!s.Info.name.StartsWith("Highway",StringComparison.Ordinal)){
                    district.Add(b.a);district.Add(b.d);
                }
            }
            var inputFocus=File.ReadAllLines(Host.FileAt("focus.txt"));
            var links=Array.ConvertAll(inputFocus[0].Split(' '),int.Parse);
            var nodes=Array.ConvertAll(inputFocus[1].Split(' '),ushort.Parse);
            length=F(inputFocus[2]);
            focusSegments=links;
            if(nodes.Length!=links.Length+1||links.Length<2||length<=0||district.Count==0)
                throw new Exception("Invalid study road");
            left=net.m_nodes.m_buffer[nodes[0]].m_position;
            right=net.m_nodes.m_buffer[nodes[nodes.Length-1]].m_position;
            focus=new int[links.Length];
            float metres=0;
            for(int j=0;j<links.Length;j++){
                int link=links[j];
                focus[j]=Array.FindIndex(roads,delegate(Road r){return r.id==link;});
                if(focus[j]<0)throw new Exception("Missing study road");
                var s=net.m_segments.m_buffer[link];
                if(!((s.m_startNode==nodes[j]&&s.m_endNode==nodes[j+1])||
                     (s.m_endNode==nodes[j]&&s.m_startNode==nodes[j+1])))throw new Exception("Study road disconnected");
                metres+=s.m_averageLength;
            }
            if(Math.Abs(metres-length)>.5f)throw new Exception("Study road length");
            lines=File.ReadAllLines(Host.FileAt("timeline.csv"));
            steps=(lines.Length-1)/2;
            if(steps*2!=lines.Length-1||steps<1)throw new Exception("Pair count");
            anchor=Math.Min(46,steps-1);
            if(File.Exists(Host.FileAt("trial.txt"))){
                string[] settings=File.ReadAllLines(Host.FileAt("trial.txt"));
                if(settings.Length!=2||settings[0]!=inputFocus[0])throw new Exception("Wrong comparison road");
                trial=Array.ConvertAll(settings[1].Split(' '),int.Parse);
                if(trial.Length!=5||trial[0]%128!=0||trial[0]-896<trial[2]||trial[0]>=trial[3]||
                   trial[1]>=trial[2]||trial[3]>=trial[4]||trial[4]>steps*128+128)
                    throw new Exception("Invalid intervention clock");
                if(File.Exists(Host.FileAt("intervention.txt"))){
                    string clock=File.ReadAllText(Host.FileAt("intervention.txt")).Trim();
                    intervention=Array.ConvertAll(clock.Split(' '),int.Parse);
                    if(intervention.Length!=6||intervention[1]!=trial[1]||intervention[2]!=trial[2]||
                       intervention[4]!=trial[3]||intervention[5]!=trial[4])
                        throw new Exception("Action clock and map disagree");
                    for(int j=0;j<6;j++)if(intervention[j]<1||(j>0&&intervention[j]<=intervention[j-1]))
                        throw new Exception("Action order");
                    Host.Log("Admission clock "+clock);
                }
                anchor=trial[0]/128-2;
                Host.Log("Scripted comparison anchor="+trial[0]+" opened="+trial[2]+" return="+trial[3]);
            }
            times=new Summary[steps*2];
            map=new short[steps*Sides][];
            comparable=new int[steps];
            using(var file=File.OpenRead(Host.FileAt("overlay.bin")))
            using(var input=new BinaryReader(file)){
                for(int i=0;i<times.Length;i++){
                    var f=Array.ConvertAll(lines[i+1].Split(','),delegate(string x){return int.Parse(x);});
                    var v=times[i]=new Summary {run=f[0],tick=f[1],frame=f[2],residents=f[3],readings=f[4],standing=f[5],
                        located=f[6],mapStanding=f[7],observed=f[8],empty=f[9],sparse=f[10]};
                    if(v.run!=i/steps||v.frame!=times[i%steps].frame||v.tick!=times[i%steps].tick||
                       v.observed+v.empty+v.sparse!=count||v.readings<=0)throw new Exception("Unpaired replay");
                    var row=map[i]=new short[count];int n=0;
                    for(int j=0;j<count;j++){
                        short x=row[j]=input.ReadInt16();
                        if(x<-1||x>1000)throw new Exception("Color range");
                        if(x>=0)n++;
                    }
                    if(v.observed!=n)throw new Exception("Coverage mismatch");
                }
                if(file.Position!=file.Length)throw new Exception("Overlay length");
            }
            // Stored map units are tenths of one percentage point. A change
            // of -0.1 pp is valid, so reserve a separate missing-data code.
            if(trial!=null){
                using(var stream=new BinaryWriter(File.Open(Host.FileAt("changes.bin"),FileMode.CreateNew))){
                    for(int i=0;i<steps;i++){
                        var row=map[2*steps+i]=new short[count];
                        for(int j=0;j<count;j++){
                            int a=map[i][j],b=map[i+steps][j];
                            short value=(a<0||b<0)?MissingChange:(short)(b-a);
                            row[j]=value;
                            if(value!=MissingChange)comparable[i]++;
                            stream.Write(value);
                        }
                    }
                }
            }
            Totals();
            var props=Singleton<InfoManager>.instance.m_properties;
            var traffic=props.m_modeProperties[(int)InfoManager.InfoMode.Traffic];
            Host.Log("Native traffic colors "+traffic.m_activeColor+" "+traffic.m_targetColor+" "+traffic.m_negativeColor+
                " secondary "+traffic.m_activeColorB+" "+traffic.m_targetColorB+" "+traffic.m_negativeColorB+" neutral "+props.m_neutralColor);
            // Use the game's actual traffic colors. Alpha controls only visibility.
            clear=Opaque(traffic.m_targetColor);
            blocked=Opaque(traffic.m_negativeColor);
            if(traffic.m_targetColor.a<.5f||traffic.m_negativeColor.a<.5f)
                throw new Exception("No native congestion colors");
            // The game exposes two endpoints. Interpolate through amber so
            // moderate delay stays legible on the grey transport map.
            busy=new Color(Mathf.Min(1,clear.g*1.17f),clear.g*.85f,blocked.b,1);
            unknown=new Color32(149,158,166,255);
            Host.Log("Replay verified roads="+count+" matched intervals="+steps);
            RenderManager.RegisterRenderableManager(this);
        }
        internal string Status(Summary record){
            if(trial==null)return record.run==0?"记录 A":"记录 B";
            if(record.run==0)return "未借道  2 + 2";
            if(intervention!=null&&record.tick>intervention[0]&&record.tick<=trial[1])return "等待封口";
            if(record.tick<=trial[1])return "原向  2 + 2";
            if(record.tick<=trial[2])return "封闭排空";
            if(intervention!=null&&record.tick>intervention[3]&&record.tick<=trial[3])return "停止新路径";
            if(record.tick<=trial[3])return "已借道  3 + 1";
            if(record.tick<=trial[4])return "归还排空";
            return "已恢复  2 + 2";
        }
        private static Color Opaque(Color c){c.a=1;return c;}
        internal string StudyValue(int index){
            int n=Use[focus[index]];
            if(Changes)return n==MissingChange?"—":(n*.1f).ToString("+0.0;-0.0;0.0",Host.Inv);
            return n<0?"—":(n*.1f).ToString("F1",Host.Inv)+"%";
        }
        internal string Extent(Camera camera){
            float x0=1,y0=1,x1=0,y1=0;
            int missed=0,n=0;
            foreach(var pt in detail?(IEnumerable<Vector3>)new[]{left,right}:district){
                var v=camera.WorldToViewportPoint(pt);
                x0=Mathf.Min(x0,v.x);y0=Mathf.Min(y0,v.y);
                x1=Mathf.Max(x1,v.x);y1=Mathf.Max(y1,v.y);n++;
                if(v.x<.015f||v.x>.985f||v.y<.12f||v.y>.983f||v.x<.2f&&v.y>.43f||v.z<=0)missed++;
            }
            return string.Format(Host.Inv,"{0},{1},{2:F4},{3:F4},{4:F4},{5:F4}",n,missed,x0,x1,y0,y1);
        }
        internal Color Shade(int sample){
            if(Changes){
                if(sample==MissingChange)return unknown;
                Color calm=new Color32(215,229,242,255);
                return Color.Lerp(calm,sample<0?clear:blocked,Mathf.Clamp01(Math.Abs(sample)/250f));
            }
            if(sample<0)return unknown;
            float k=Mathf.Clamp01(sample/500f);
            return k<=.5f?Color.Lerp(clear,busy,k*2):Color.Lerp(busy,blocked,k*2-1);
        }
        public override void EndOverlay(RenderManager.CameraInfo info){
            // Never spend the city draw budget behind an opaque film panel.
            if(!enabled||screened)return;
            try{
                var overlay=Singleton<RenderManager>.instance.OverlayEffect;
                var values=Use;
                int n=0;
                // Below-sample links are drawn first. Never let a grey ramp
                // conceal observations on the carriageway beneath it.
                for(int pass=0;pass<2;pass++)for(int j=0;j<count;j++){
                    var road=roads[j];
                    bool missing=Changes?values[j]==MissingChange:values[j]<0;
                    if(missing!=(pass==0)||!info.m_bounds.Intersects(road.bounds))continue;
                    Color color=Shade(values[j]);
                    color.a=pass==0?.82f:1f;
                    float size=road.width*(detail?.62f:1.12f);
                    overlay.DrawBezier(info,color,road.curve,size,.2f,.2f,-1f,1600f,false,false);
                    n++;
                }
                // The game's overlay shader can mix overlapping colours.
                // Keep the cyan study guides outside the measurement stroke.
                foreach(int index in focus){
                    var road=roads[index];
                    var b=road.curve;
                    Vector3 normal=Vector3.Cross(Vector3.up,b.d-b.a).normalized;
                    float width=detail?.65f:4.5f;
                    float edge=road.width*(detail?.62f:1.12f)+width+(detail?.16f:2f);
                    for(int s=-1;s<=1;s+=2){
                        var v=normal*edge*s;
                        var line=new Bezier{a=b.a+v,b=b.b+v,c=b.c+v,d=b.d+v};
                        overlay.DrawBezier(info,selectedColor,line,width,.1f,.1f,-1f,1600f,false,false);
                    }
                }
                painted=values;
                drawn=n;rounds++;frame=Time.frameCount;
            }catch(Exception e){Host.Log("ERROR overlay "+e);enabled=false;}
        }
    }
}
