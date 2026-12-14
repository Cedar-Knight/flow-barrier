using System;
using System.Collections.Generic;
using TidalDecision;

namespace TidalRegion {
    internal static class Checks {
        private static void ExpectInvalid(Action f) {
            try{f();}catch(ArgumentException){return;}
            throw new Exception("Invalid observation accepted");
        }
        public static void RunAll(Layout net){
            for(int pct=0;pct<=100;pct++){
                int served=0;
                for(int t=0;t<200;t+=2){
                    Data.Require(Run.Service(t,pct)==Run.Service(t+1,pct),"Incomplete two-second slot");
                    if(Run.Service(t,pct))served++;
                }
                Data.Require(served==pct,"Wrong fractional service");
            }
            ExpectInvalid(()=>Moment.Read(double.NaN,0,0,0,0,1));
            ExpectInvalid(()=>Moment.Read(0,0,1.1,0,0,1));
            ExpectInvalid(()=>new PairController(new[]{1.0,0},new[]{1.0,1},1,15));
            var ctrl=new PairController(new[]{10.0,12.0,9.0,8.0},new[]{5.0,5.0,5.0,5.0},2,15);
            var field=new Moment[7,2];
            ExpectInvalid(()=>ctrl.Observe(new Moment[3,2],2,2));
            ExpectInvalid(()=>ctrl.Observe(field,1,0));
            for(int p=3;p<7;p++){
                field[p,0]=Moment.Read(.90,.87,.91,.18,.07,1);
                field[p,1]=Moment.Read(.08,.08,.99,.03,.01,1);
            }
            for(int t=0;t<6;t++)ctrl.Observe(field,2,2);
            Data.Require(ctrl.West.Wanted==1&&ctrl.East.Wanted==1,"No bid for bilateral evidence");
            for(int p=5;p<7;p++)field[p,0]=Moment.Read(.2,0,.01,.98,.99,1);
            for(int t=0;t<3;t++)ctrl.Observe(field,2,2);
            Data.Require(ctrl.East.Forward.Alert&&ctrl.West.Wanted==0&&ctrl.East.Wanted==0,"Back pressure veto");
            for(int p=3;p<7;p++)for(int d=0;d<2;d++)field[p,d]=new Moment();
            ctrl.Observe(field,2,2);ctrl.Observe(field,2,2);
            Data.Require(ctrl.West.Wanted==0&&ctrl.East.Wanted==0&&ctrl.East.Forward.Confidence==0,"Stale measurements");
            for(int p=3;p<7;p++){
                field[p,0]=Moment.Read(.81,.77,p==6?.25:.91,p==6?.35:.18,.03,1);
                field[p,1]=Moment.Read(.08,.08,.98,.03,.01,1);
            }
            for(int t=0;t<6;t++)ctrl.Observe(field,2,2);
            Data.Require(ctrl.East.Forward.Crawl&&ctrl.West.Wanted==0,"Slow receiving link without a stopped queue");
            var cells=Array.ConvertAll(net.Roads,s=>new Cell(s));
            var logs=new List<string>();
            var gate=new Interlock(0,net,cells,9,logs.Add);
            gate.Request=1;
            gate.Step(0,false);
            Data.Require(!gate.Busy,"Started without interlock");
            var lane=cells[net.Strip[0,1]].Tracks[1];
            lane.Cars.Enqueue(new Car(1,new Trip(1,1),net));
            for(int t=1;t<80;t++){gate.Step(t,true);gate.Check();}
            Data.Require(gate.Move<0&&gate.Busy&&cells[net.Strip[0,1]].AcceptLanes==1,"Occupied transfer");
            lane.Cars.Dequeue();
            gate.Step(80,true);gate.Step(81,false);
            Data.Require(gate.Move<0,"Missing clearance treated as empty");
            gate.Step(82,true);gate.Step(83,true);
            Data.Require(gate.Move==83,"Incorrect clearance rule");
            for(int t=84;t<94;t++)gate.Step(t,false);
            Data.Require(gate.Verified<0&&gate.Split==2,"Transfer continued with missing clearance");
            for(int t=94;t<=102;t++)gate.Step(t,true);
            Data.Require(gate.Verified==102&&gate.Split==2,"Early opening");
            for(int t=103;t<=105;t++)gate.Step(t,false);
            gate.Step(106,true);gate.Step(107,true);
            Data.Require(gate.Split==2,"Interrupted post-check counted");
            gate.Step(108,true);
            gate.Check();
            Data.Require(gate.Split==3&&!gate.Busy,"Failed to open");
            gate.Request=-1;
            for(int t=109;t<=166;t++)gate.Step(t,true);
            Data.Require(gate.Split==2,"Skipped neutral");
            for(int t=167;t<=228;t++)gate.Step(t,true);
            gate.Check();
            Data.Require(gate.Split==1&&gate.Changes==3,"Return or reverse failed");
            gate.Request=0;
            var stuck=cells[net.Strip[0,1]].Tracks[2];
            stuck.Cars.Enqueue(new Car(2,new Trip(2,1),net));
            int blocked=-1,aborted=-1;
            for(int t=229;t<=424;t++){
                gate.Step(t,true);
                if(gate.Busy&&blocked<0)blocked=t;
                if(gate.Aborts>0){aborted=t;break;}
            }
            Data.Require(blocked>0&&aborted-blocked==150&&gate.Aborts==1&&gate.Split==1&&!gate.Busy,"Drain timeout");
            stuck.Cars.Dequeue();
            var g2=new Interlock(1,net,cells,9,null);
            g2.Request=-1;g2.Step(0,true);g2.Request=0;g2.Step(1,true);
            Data.Require(g2.Aborts==1&&g2.Split==2&&!g2.Busy,"Withdrawn loan");
            Console.WriteLine("Passed input bounds, pressure, sensor loss, occupied strip, missing confirmation, hold, release, timeout and neutral reversal.");
        }
    }
}
