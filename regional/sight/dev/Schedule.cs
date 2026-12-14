// Offline audit only. Reconstruct each scheduled tick using a separate
// process under the game's Mono runtime. Never link to the decision replayer.
using System;
using System.Globalization;
using System.Collections.Generic;
internal static class Schedule {
    public static void Main(string[] args){
        if(args.Length!=2)throw new ArgumentException("request seed and flow");
        int seed=Int32.Parse(args[0],CultureInfo.InvariantCulture);
        int a=0,b=0;
        switch(args[1]){
            case "Balanced":a=39;b=39;break;
            case "Morning":a=120;b=10;break;
            case "Evening":a=10;b=120;break;
            default:throw new ArgumentException("flow");
        }
        int[,] counts={{8,8},{a,b},{27,27}};
        int[] at={0,512,3072,5376};
        var times=new List<int>();
        for(int d=0;d<2;d++)for(int w=0;w<3;w++){
            var rng=new Random(seed+d*31+at[w]);
            int n=counts[w,d],span=at[w+1]-at[w];
            for(int j=0;j<n;j++){
                int left=span*j/n;
                int duration=(span*j+span)/n-left;
                int tick=at[w]+left+rng.Next(2*duration/3);
                times.Add(2*tick+d);
            }
        }
        times.Sort();
        foreach(int value in times)Console.WriteLine((value/2)+","+(value%2));
    }
}
