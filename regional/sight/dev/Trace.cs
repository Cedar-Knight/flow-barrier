// Portable decision replayer. Its only input is actuator state and rolling
// optical messages. No Unity DLL, scenario name, files or trip data.
using System;
using System.Collections.Generic;
using System.Globalization;
using TidalSight;

internal static class Replay {
    static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
    static CounterWindow ReadWindow(string[] s,ref int k){
        string v=s[k++];
        if(v=="-")return null;
        double at=double.Parse(v,Inv);
        var w=new float[18];
        for(int i=0;i<18;i++)w[i]=float.Parse(s[k++],Inv);
        return new CounterWindow(at,w);
    }
    static void Append(List<string> data,Advice r){
        data.Add(r.Valid?"1":"0");data.Add(r.Desired.ToString(Inv));
        data.Add(r.Level.ToString(Inv));
        foreach(double v in new double[]{r.Forward,r.Backward,r.ForwardRoom,r.BackwardRoom,r.Confidence})
            data.Add(v.ToString("R",Inv));
    }
    public static void Main(string[] args){
        if(args.Length!=1||(args[0]!="1"&&args[0]!="2"&&args[0]!="5"))throw new ArgumentException("site count");
        int n=int.Parse(args[0],Inv);
        bool single=n==1;
        var policy=new OpticalPolicy();
        string row;
        while((row=Console.ReadLine())!=null){
            var s=row.Split(',');
            int time=int.Parse(s[0],Inv),width=int.Parse(s[1],Inv),pending=int.Parse(s[2],Inv),k=4;
            bool restore=s[3]=="1";
            var w=ReadWindow(s,ref k);
            var e=ReadWindow(s,ref k);
            var input=new CounterWindow[n];
            input[0]=w;
            if(n>1)input[1]=e;
            for(int j=2;j<n;j++)input[j]=ReadWindow(s,ref k);
            if(k!=s.Length||(single&&e!=null))throw new ArgumentException("unexpected field");
            int ask=policy.EvaluateArray(time,width,pending!=0,input);
            int act=OpticalPolicy.Command(ask,width,pending,restore);
            var data=new List<string>{time.ToString(Inv),policy.Usable?"1":"0",ask.ToString(Inv),act.ToString(Inv)};
            Append(data,policy.West);Append(data,policy.East);
            Console.WriteLine(string.Join(",",data.ToArray()));
        }
    }
}
