using System;
using TidalSight;

internal static class PolicyTests {
    static CounterWindow Packet(int t,int f,int b,float exposure=128){
        return new CounterWindow(t-7,new float[]{128,exposure,8, f,f,f,1,0,.95f,.7f, b,b,b,1,0,.95f,.7f, 15});
    }
    static void Need(bool condition){if(!condition)throw new Exception("Gate regression");}
    public static void Main(){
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
