// Same silent decoder as the UI. Hash the first and last decoded RGB
// frame and verify the exact frame count with no Cities process.
using System;
using System.Diagnostics;
using System.Threading;
using System.Security.Cryptography;
namespace TidalCity {
    internal static class DecodeScene {
        private static int Main(string[] arg){
            try{return Run(arg);}
            catch(Exception e){Console.Error.WriteLine(e);return 3;}
        }
        private static int Run(string[] arg){
            int count=int.Parse(arg[2]),n=0;
            int fps=arg.Length>3?int.Parse(arg[3]):24;
            int[] starts=arg.Length>4?Array.ConvertAll(arg[4].Split(','),int.Parse):new int[0];
            byte[][] expected=new byte[starts.Length][];
            var clock=Stopwatch.StartNew();
            using(var input=new SceneReader(arg[0],arg[1],count,0,fps))
            using(var hash=SHA256.Create()){
                while(true){
                    bool end;
                    var b=input.Next(out end);
                    if(end)break;
                    if(clock.ElapsedMilliseconds>=90000)throw new Exception("No movie data");
                    if(b==null){Thread.Sleep(1);continue;}
                    if(b.Length!=1600*900*3)return 2;
                    if(n==0||n==count-1)
                        Console.WriteLine(n+" "+BitConverter.ToString(hash.ComputeHash(b)).Replace("-","").ToLowerInvariant());
                    for(int j=0;j<starts.Length;j++)if(n==starts[j])expected[j]=hash.ComputeHash(b);
                    input.Release(b);
                    n++;
                }
            }
            for(int j=0;j<starts.Length;j++){
                clock.Restart();
                using(var input=new SceneReader(arg[0],arg[1],count,starts[j],fps))
                using(var hash=SHA256.Create()){
                    while(true){
                        bool end;
                        var b=input.Next(out end);
                        if(end||clock.ElapsedMilliseconds>=15000)throw new Exception("No chapter");
                        if(b==null){Thread.Sleep(1);continue;}
                        if(expected[j]==null||!System.Linq.Enumerable.SequenceEqual(hash.ComputeHash(b),expected[j]))
                            throw new Exception("Seek failed at "+starts[j]);
                        Console.WriteLine("Exact seek "+starts[j]);
                        input.Release(b);
                        break;
                    }
                }
            }
            Console.WriteLine("Decoded "+n);
            return n==count?0:1;
        }
    }
}
