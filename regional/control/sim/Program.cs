using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Collections.Generic;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Diagnostics;

namespace TidalRegion {
    internal sealed partial class Run {
        private static int P95(List<int> times){
            times.Sort();
            return times.Count==0?0:times[(times.Count*95-1)/100];
        }
        internal const string Header="map,case,policy,sites,transfer,demand_sha,route_sha,trips,completed,waiting,driving,nominal,at_peak,j_peak,b_peak,at_end,j_end,b_end,remaining,end_s,queue_s,peak_queue,branch_queue,receiver_full,both_full,first_full,first_both,blocked_at_j,first_block_j,rejected_moves_j,r_j_peak,r_j_end,r_full,r_both,r_blocked,r_first_block,r_rejected,borrowed,old_demand_moves,changes,aborts,closing,checks,blocked_checks,max_drain,votes,same,positive,matched,request_windows,pair_windows,samples,fill_mae,entry_mae,exit_mae,queue_mae,alert_windows,outside_alerts,first_alert,episode_alerts,first_new_alert,alert_starts,trip_sha";
        internal const string Streams="ARCH";
        internal static string Columns(){
            string s=Header;
            foreach(char c in Streams)foreach(string k in new[]{"n","total","wait","p95","peak","end","borrowed"})s+=","+c+"_"+k;
            return s;
        }
        internal string Save(string folder){
            var all=new List<int>[4];
            int[] sum=new int[4],wait=new int[4],peak=new int[4],last=new int[4],borrow=new int[4];
            for(int i=0;i<4;i++)all[i]=new List<int>();
            string key=scene.Name+"."+rule;
            string file=Path.Combine(folder,key+".bin.gz");
            int free=0;
            using(var stream=new FileStream(file,FileMode.CreateNew,FileAccess.Write,FileShare.None,16384))
            using(var zipped=new GZipStream(stream,CompressionMode.Compress))
            using(var w=new BinaryWriter(zipped)){
                w.Write(0x32444954); // TID2. Requests and route identities are in the paired demand file.
                w.Write(cars.Length);
                foreach(Car v in cars){
                    int cat=v.Category;
                    Data.Require(v.Finish>=v.Enter&&v.Finish<=MaxTime,"Invalid exit");
                    Data.Require(cat<3?v.AtJ>=v.Enter&&v.AtJ<v.Finish:v.AtJ<0,"Unmatched gate");
                    Data.Require((cat==0||cat==2)?v.AtB==v.Finish:v.AtB<0,"Unmatched exit");
                    w.Write((short)v.Enter);w.Write((short)v.AtJ);w.Write((short)v.Finish);
                    w.Write((short)v.Nominal);w.Write((byte)(v.Borrowed?1:0));
                    free+=v.Nominal;
                    int total=v.Finish-v.Start;
                    all[cat].Add(total);sum[cat]+=total;wait[cat]+=v.Enter-v.Start;
                    if(v.Finish<scene.End)peak[cat]++;
                    if(v.Finish<End)last[cat]++;
                    if(v.Borrowed)borrow[cat]++;
                }
            }
            var utf=new UTF8Encoding(false);
            if(record){
                File.WriteAllLines(Path.Combine(folder,key+".decisions.csv"),
                   new[]{"t,west,east,vote_w,vote_e,ref_w,ref_e,request_w,request_e,w_in_pressure,w_out_pressure,e_in_pressure,e_out_pressure,w_conf,e_conf,w_fill,e_fill,w_actual,e_actual,alarm"}.Concat(audit.Log),utf);
                File.WriteAllLines(Path.Combine(folder,key+".observations.csv"),
                   new[]{"t,site,direction,enter,leave,speed_ratio,occupancy,stopped"}.Concat(readings),utf);
            }
            var x=new List<object>{net.City,scene.Name,rule,limit,duration,scene.Sha,net.RouteHash,cars.Length,completed,waitingSum,
                driveSum,free,atPeak,jAtPeak,bAtPeak,atEnd,jAtEnd,servedAtEnd,cars.Length-atEnd,endTrip,approachSeconds,
                queueMax,branchMax,spill,upstream,earliestSpill,spread,blockedAtJ,firstBlockedJ,blockingAttempts,
                reverseJPeak,reverseJEnd,reverseFull,reverseBoth,reverseBlock,firstReverseBlock,reverseAttempts,
                borrow.Sum(),priorDemandMoves,
                doors.Sum(d=>d.Changes),doors.Sum(d=>d.Aborts),doors.Sum(d=>d.ClosedTime),
                doors.Sum(d=>d.Checks),doors.Sum(d=>d.BlockedChecks),doors.Max(d=>d.MaxDrain),
                audit.Votes,audit.Equal,audit.Request,audit.Recall,audit.OpenTicks,audit.PairTicks,audit.ExitSamples};
            bool estimates=rule!="fixed"&&rule!="clock"&&rule!="local";
            foreach(double error in new[]{audit.FillError,audit.EntryError,audit.ExitError,audit.QueueError})
                x.Add(estimates?Data.F(error/audit.ExitSamples):"");
            x.AddRange(new object[]{audit.Alarms,audit.FalseAlarm,audit.FirstAlert,audit.AlertsInEpisode,audit.FirstNewAlert,audit.Starts,Data.Digest(file)});
            for(int i=0;i<4;i++)x.AddRange(new object[]{all[i].Count,sum[i],wait[i],P95(all[i]),peak[i],last[i],borrow[i]});
            return string.Join(",",x);
        }
    }

    internal static class Program {
        public static int Main(string[] args) {
            try{
                Thread.CurrentThread.CurrentCulture=Data.Invariant;
                if(args.Length>0&&args[0]=="self-test"){Checks.RunAll(new Layout(args[1]));return 0;}
                if(args.Length<6)throw new ArgumentException("Region map_folder demand_folder new_output policies workers move_seconds [trace_case] [case_prefix]");
                var net=new Layout(args[0]);
                var timer=Stopwatch.StartNew();
                var root=args[1];string output=args[2];
                var policies=args[3].Split(',');
                int w=Data.Num(args[4]),transfer=Data.Num(args[5]);
                string tracing=args.Length>6?args[6]:"";
                string prefix=args.Length>7?args[7]:"";
                Data.Require(w>0&&w<=32&&policies.Distinct().Count()==policies.Length,"Workers or strategy list");
                var source=Path.Combine(root,"cases.csv");
                Scenario[] cases=Data.Rows(source,true).Where(r=>r[0].StartsWith(prefix,StringComparison.Ordinal)).
                    Select(r=>new Scenario(net,r,root)).ToArray();
                Data.Require(cases.Length>0&&cases.Select(r=>r.Name).Distinct().Count()==cases.Length,"Case selection");
                Data.Require(!Directory.Exists(output),"Output exists");
                Directory.CreateDirectory(output);
                string[] summary=new string[policies.Length*cases.Length];
                string[][] events=new string[summary.Length][];
                int done=0;
                Parallel.For(0,summary.Length,new ParallelOptions{MaxDegreeOfParallelism=w},i=>{
                    Thread.CurrentThread.CurrentCulture=Data.Invariant;
                    Scenario job=cases[i/policies.Length];
                    string rule=policies[i%policies.Length];
                    try{
                        var run=new Run(net,job,rule,transfer,tracing=="*"||job.Name==tracing);
                        run.Execute();
                        summary[i]=run.Save(output);
                        events[i]=run.changes.Select(e=>net.City+","+job.Name+","+rule+","+e).ToArray();
                        int count=Interlocked.Increment(ref done);
                        if(count%100==0)Console.WriteLine("{0} {1}/{2} {3:0.0}s",net.City,count,summary.Length,timer.Elapsed.TotalSeconds);
                    }catch(Exception err){throw new Exception(job.Name+" "+rule+" "+err.Message,err);}
                });
                var utf=new UTF8Encoding(false);
                File.WriteAllLines(Path.Combine(output,"runs.csv"),new[]{Run.Columns()}.Concat(summary),utf);
                File.WriteAllLines(Path.Combine(output,"changes.csv"),new[]{"map,case,policy,zone,t,phase,before,target,occupied"}.Concat(events.SelectMany(x=>x)),utf);
                File.WriteAllLines(Path.Combine(output,"complete.txt"),new[]{Data.Digest(source),Data.Digest(Path.Combine(output,"runs.csv")),Data.Digest(Path.Combine(output,"changes.csv"))},utf);
                Console.WriteLine("Completed {0} | {1} runs | {2:0.00}s",net.City,summary.Length,timer.Elapsed.TotalSeconds);
                return 0;
            }catch(Exception ex){
                Console.Error.WriteLine(ex);return 1;
            }
        }
    }
}
