using System;
using TidalSight;

internal static class PolicyTests {
    static CounterWindow Packet(int t,int f,int b,float exposure=128){
        return new CounterWindow(t-7,new float[]{128,exposure,8, f,f,f,1,0,.95f,.7f, b,b,b,1,0,.95f,.7f, 15});
    }
    static void Need(bool condition){if(!condition)throw new Exception("Gate regression");}
    static void BoundaryChecks(){
        var baseline=Packet(128,2,1);
        Need(baseline.Valid(121)&&baseline.Valid(149));
        Need(!baseline.Valid(120.999)&&!baseline.Valid(149.001));
        Need(Packet(128,2,2,104f).Valid(128));
        Need(!Packet(128,2,2,103.99f).Valid(128));
        var gap=(float[])baseline.Values.Clone();
        gap[2]=21.001f;
        Need(!new CounterWindow(121,gap).Valid(128));
        gap[2]=21f;
        gap[17]=-1;
        Need(!new CounterWindow(121,gap).Valid(128));
        for(int k=0;k<18;k++){
            var values=(float[])baseline.Values.Clone();
            values[k]=(k%2==0)?float.NaN:float.PositiveInfinity;
            bool rejected=false;
            try{new CounterWindow(121,values);}catch(ArgumentException){rejected=true;}
            Need(rejected);
        }
        var rand=new Random(7219);
        foreach(int count in new[]{1,2,5}){
            var policy=new OpticalPolicy();
            var mirror=new OpticalPolicy();
            var args=new CounterWindow[count];
            var other=new CounterWindow[count];
            for(int k=1;k<=3600;k++){
                int t=k*128;
                bool moving=rand.Next(7)==0;
                int width=1+rand.Next(3);
                bool blind=k%19==0;
                for(int j=0;j<count;j++){
                    int f=rand.Next(8),b=rand.Next(8),latency=rand.Next(9)==0?65:0;
                    int opposite=count==1?0:j==0?1:j==1?0:6-j;
                    bool absent=blind||rand.Next(12)==0;
                    args[j]=absent?null:Packet(t-latency,f,b);
                    other[opposite]=absent?null:Packet(t-latency,b,f);
                }
                var target=policy.EvaluateArray(t,width,moving,args);
                var reverse=mirror.EvaluateArray(t,4-width,moving,other);
                Need(target+reverse==4&&policy.Usable==mirror.Usable);
                Need(target>=1&&target<=3&&Math.Abs(width-target)<=1);
                if(blind||moving||!policy.Usable)Need(target==width);
            }
        }
        Console.WriteLine("Verified validity limits and 10800 paired direction-mirror decisions");
    }
    public static void Main(){
        BoundaryChecks();
        for(int sign=-1;sign<=1;sign+=2)foreach(bool single in new bool[]{true,false}){
            Need(OpticalPolicy.Command(2,2,sign,false)==2+sign);
            Need(OpticalPolicy.Command(2+sign,2+sign,-sign,false)==2);
            Need(OpticalPolicy.Command(2+sign,2,0,true)==2);
            var p=new OpticalPolicy();
            for(int i=1;i<=16;i++){
                int t=i*128;
                var n=Packet(t,sign>0?5:0,sign>0?0:5);
                var balance=Packet(t,2,2);
                int width=i>10?2+sign:2;
                var sample=i>13?balance:n;
                if(i==2||i==8)sample=null;
                if(i==4)sample=Packet(t,6,0,77f);
                if(i==6)sample=Packet(t-65,6,0);
                int target=p.Evaluate(t,width,i==11||i==12,sample,single?null:sample,single);
                if(i<10)Need(target==2);
                else if(i<=13)Need(target==2+sign);
                if(i==16)Need(target==2);
            }
        }
        var q=new OpticalPolicy();
        for(int t=128;t<128*16;t+=128){
            Need(q.Evaluate(t,2,false,Packet(t,6,0),Packet(t,0,6),false)==2);
            Need(q.Evaluate(t,2,false,Packet(t,6,0),null,false)==2);
        }
        var r=new OpticalPolicy();
        for(int t=128;t<128*30;t+=128)Need(r.Evaluate(t,2,false,Packet(t,2,2),null,true)==2);
        foreach(int sign in new[]{-1,1}){
            var a=new OpticalPolicy();
            for(int i=1;i<=10;i++){
                int t=i*128;
                var support=Packet(t,sign>0?5:0,sign>0?0:5);
                var opposite=Packet(t,sign<0?5:0,sign<0?0:5);
                var input=new[]{support,support,support,support,support};
                if(i<3)input[4]=opposite;
                if(i>=3&&i<=4)input[sign>0?1:0]=null;
                if(i==5||i==6){input[2]=null;input[4]=null;}
                if(i==7||i==8)input[4]=null;
                int proposal=a.EvaluateArray(t,2,false,input);
                if(i<=6)Need(proposal==2);
                if(i>=8)Need(proposal==2+sign);
                if(i==6)Need(!a.Usable);
            }
            for(int i=11;i<=15;i++){
                int t=i*128;
                var v=Packet(t,1,1);
                int proposed=a.EvaluateArray(t,2+sign,false,new[]{v,v,v,v,v});
                if(i==15)Need(proposed==2);
            }
        }
        bool failed=false;
        try{Packet(128,1,2,float.NaN);}catch(ArgumentException){failed=true;}
        Need(failed);
        Console.WriteLine("Passed two directions, one, two and five sites, stale, absent, conflicting, low exposure, balance and release");
    }
}
