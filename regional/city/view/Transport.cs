// The public replay uses exactly the same read-only paired timeline as the
// isolated viewer. The unattended rehearsal operates the native buttons.
using System;
using System.Collections.Generic;
using ColossalFramework.UI;
using UnityEngine;
namespace TidalCity {
    internal sealed partial class RoadHud {
        private UIButton transport,jump,leave;
        private UILabel difference;
        private bool playing;
        private float next;
        internal bool leaveRequested;
        private readonly List<int> marks=new List<int>();
        private int Index{get{return layer.selected%layer.steps;}}
        private void CreateTransport(){
            marks.Add(0);
            if(layer.trial!=null){
                // First stable sample inside each phase. Times in the table
                // represent the just-completed 256-tick window.
                int[] points=layer.intervention??layer.trial;
                for(int i=layer.intervention==null?1:0;i<points.Length;i++){
                    int step=(points[i]+127)/128;
                    if(step<layer.steps&&!marks.Contains(step))marks.Add(step);
                }
            }
            if(!marks.Contains(layer.anchor))marks.Add(layer.anchor);
            if(!marks.Contains(layer.steps-1))marks.Add(layer.steps-1);
            marks.Sort();
            transport=Button("播放",17,561,85,Toggle);
            jump=Button("下一阶段",106,561,113,Jump);
            leave=Button("退出回放",223,561,105,delegate{leaveRequested=true;});
            difference=Text("",21,609,310,30,.84f,White);
        }
        private void RefreshTransport(){
            int i=Index;
            var a=layer.times[i];var b=layer.times[layer.steps+i];
            if(a.frame!=b.frame||a.tick!=b.tick)throw new Exception("Frame pairing lost");
            float change=(b.Share-a.Share)*100;
            difference.text=(layer.trial==null?"B − A":"全城近停差")+"   "+
                change.ToString("+0.0;-0.0;0.0",Host.Inv)+" 个百分点";
            transport.text=playing?"暂停":i==layer.steps-1?"重播":"播放";
            jump.text=i==layer.steps-1?"回到起点":"下一阶段";
        }
        private void Toggle(){
            if(layer.all){
                layer.all=false;
                Select(layer.Side,0,layer.detail);
            }
            playing=!playing;
            if(playing&&Index==layer.steps-1)Select(layer.Side,0,layer.detail);
            next=Time.realtimeSinceStartup+.42f;
            RefreshTransport();
        }
        private void Jump(){
            if(layer.all){
                if(HasBars){playing=false;layer.all=false;Select(layer.Side,layer.anchor,layer.detail);}
                else ToggleOverview();
                return;
            }
            playing=false;
            int target=0;
            foreach(int i in marks)if(i>Index){target=i;break;}
            Select(layer.Side,target,layer.detail);
        }
        internal void Advance(float now){
            if(!playing||now<next)return;
            next=now+.42f;
            if(Index>=layer.steps-2)playing=false;
            Select(layer.Side,Math.Min(Index+1,layer.steps-1),layer.detail);
        }
        internal void CheckTransport(){
            int start=Index;
            if(start+1>=layer.steps||marks.Count<3)throw new Exception("No replay range");
            transport.SimulateClick();Advance(next);
            if(Index!=start+1||!playing)throw new Exception("Play control");
            transport.SimulateClick();
            if(playing)throw new Exception("Pause control");
            earlier.SimulateClick();
            if(Index!=start)throw new Exception("Back control");
            int first=marks.IndexOf(start);
            for(int k=1;k<=marks.Count;k++){
                jump.SimulateClick();
                if(Index!=marks[(first+k)%marks.Count])throw new Exception("Jump control");
            }
            runB.SimulateClick();
            if(layer.Side!=1||Index!=start)throw new Exception("Clock lock");
            if(change!=null){
                change.SimulateClick();
                later.SimulateClick();focus.SimulateClick();
                if(layer.Side!=2||Index!=start+1||!layer.detail)throw new Exception("Change map seek");
                earlier.SimulateClick();focus.SimulateClick();
                if(layer.Side!=2||Index!=start||layer.detail)throw new Exception("Change map lock");
                Host.Log("Change map OK lock seek focus");
            }
            runA.SimulateClick();
            leave.SimulateClick();
            if(!leaveRequested)throw new Exception("Quit control");
            leaveRequested=false;
            Host.Log("Transport OK stages="+marks.Count+" play pause jump lock exit");
        }
    }
}
