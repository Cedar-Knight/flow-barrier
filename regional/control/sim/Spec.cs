// Standalone finite-storage road simulator. No game assemblies and no image input.
using System;
using System.IO;
using System.Collections.Generic;
using System.Globalization;
using System.Security.Cryptography;
using System.Text;

namespace TidalRegion {
    internal static class Data {
        internal static readonly CultureInfo Invariant=CultureInfo.InvariantCulture;
        internal static void Require(bool ok,string why){if(!ok)throw new InvalidDataException(why);}
        internal static int Num(string s){return int.Parse(s,Invariant);}
        internal static string Precise(double d){return d.ToString("G17",Invariant);}
        internal static string F(double d){return d.ToString("0.#####",Invariant);}
        internal static string Digest(string path){
            using(var f=File.OpenRead(path))using(var hash=SHA256.Create()){
                return BitConverter.ToString(hash.ComputeHash(f)).Replace("-","").ToLowerInvariant();
            }
        }
        internal static IEnumerable<string[]> Rows(string path,bool header){
            using(var f=File.OpenText(path)){
                if(header)f.ReadLine();
                while(!f.EndOfStream){var s=f.ReadLine();if(!string.IsNullOrEmpty(s))yield return s.Split(',');}
            }
        }
        internal static int[] Numbers(string line){return Array.ConvertAll(line.Split(' '),Num);}
        internal static long Pair(int a,int b){return ((long)a<<32)+(uint)b;}
    }

    internal sealed class CellSpec {
        public int Id,Start,End,Count,Travel,Storage,Phase,Index=-1,Zone=-1,Direction=-1,Position=-1;
        public bool Signal,Major;
        public double Length;
        public CellSpec(string[] row){
            Id=Data.Num(row[0]);Start=Data.Num(row[1]);End=Data.Num(row[2]);
            Length=double.Parse(row[3],Data.Invariant);
            Count=Data.Num(row[4]);Travel=Data.Num(row[5]);Storage=Data.Num(row[6]);
            Signal=row[7]=="1";Major=row[8]=="1";
            Data.Require(Count>0&&Travel>0&&Storage>0&&Start!=End,"Bad physical road");
        }
    }

    internal sealed class Layout {
        public readonly CellSpec[] Roads;
        public readonly int[][] Paths;
        public readonly int[] Order;
        public readonly int Join,Count,Branch;
        public readonly string RouteHash,City;
        public readonly int[,] Strip;
        public readonly int[] Storage,Seconds;
        public Layout(string root){
            City=Path.GetFileName(Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar));
            var cells=new List<CellSpec>();
            var lookup=new Dictionary<int,int>();
            foreach(var a in Data.Rows(Path.Combine(root,"cells.csv"),true)){
                var c=new CellSpec(a);c.Index=cells.Count;lookup.Add(c.Id,c.Index);cells.Add(c);
            }
            Roads=cells.ToArray();
            var links=new HashSet<long>();
            foreach(var v in Data.Rows(Path.Combine(root,"movements.csv"),true))
                links.Add(Data.Pair(Data.Num(v[0]),Data.Num(v[1])));
            var trips=new List<int[]>();
            var file=Path.Combine(root,"routes.csv");RouteHash=Data.Digest(file);
            foreach(var v in Data.Rows(file,true)){
                int[] ids=Data.Numbers(v[1]);
                for(int j=1;j<ids.Length;j++){
                    Data.Require(links.Contains(Data.Pair(ids[j-1],ids[j])),"Unlisted turn");
                    Data.Require(Roads[lookup[ids[j-1]]].End==Roads[lookup[ids[j]]].Start,"Broken route");
                }
                Data.Require(v[0]==("ARCH"[Math.Min(3,trips.Count)]).ToString(),"Unexpected stream");
                trips.Add(Array.ConvertAll(ids,x=>lookup[x]));
            }
            Paths=trips.ToArray();
            Count=Paths[0].Length;Branch=Paths[2][0];Join=Array.IndexOf(Paths[0],Paths[2][1]);
            Data.Require(Join>0&&Join<Count&&Count==Paths[1].Length,"Need a competing internal approach");
            Strip=new int[Count,2];Storage=new int[Count];Seconds=new int[Count];
            for(int j=0;j<Count;j++){
                Strip[j,0]=Paths[0][j]; Strip[j,1]=Paths[1][Count-1-j];
                var c=Roads[Strip[j,0]]; var r=Roads[Strip[j,1]];
                Data.Require((c.Id^1)==r.Id&&c.Count==2&&r.Count==2&&c.Zone<0&&r.Zone<0,"Not four disjoint strips");
                c.Zone=r.Zone=j<Join?0:1;
                c.Position=r.Position=j;c.Direction=0;r.Direction=1;
                Storage[j]=c.Storage;
                Seconds[j]=c.Travel;
            }
            // A signal has one clock shared by all approaches at its junction.
            var corridorNodes=new HashSet<int>();
            foreach(int road in Paths[0]){corridorNodes.Add(Roads[road].Start);corridorNodes.Add(Roads[road].End);}
            foreach(CellSpec c in Roads)c.Phase=corridorNodes.Contains(c.End)?0:c.End%45;
            Order=new int[Count+3];
            var sites=new HashSet<int>();
            foreach(var row in Data.Rows(Path.Combine(root,"sites.csv"),true)){
                int id=Data.Num(row[0]); int rank=Data.Num(row[5])-1;
                Data.Require(sites.Add(id),"Duplicate site");
                Order[rank]=id;
            }
            Data.Require(sites.SetEquals(Order)&&sites.Count==Count+3,"Site map incomplete");
        }
    }

    internal sealed class Trip {
        public readonly int Depart,Pattern;
        public Trip(int depart,int pattern){Depart=depart; Pattern=pattern;}
    }
    internal sealed class Scenario {
        public readonly string Name,Kind,Sha;
        public readonly int Seed,Plan,Start,End,Onset,Until,Location,Cut,Drop;
        public readonly int CapacityPct;
        public readonly double Speed;
        public readonly int[] Shuffle;
        public readonly Trip[] Demand;
        public Scenario(Layout net,string[] a,string root){
            Name=a[0];Kind=a[1];Seed=Data.Num(a[2]);Plan=Data.Num(a[3]);Start=Data.Num(a[4]);
            End=Data.Num(a[5]);Onset=Data.Num(a[6]);Until=Data.Num(a[7]);Location=Data.Num(a[8]);
            CapacityPct=Data.Num(a[9]);Speed=Data.Num(a[10])*.01;Cut=Data.Num(a[11]);Drop=Data.Num(a[12]);
            Data.Require(CapacityPct>=0&&CapacityPct<=100&&Speed>0&&Speed<=1&&Onset<=Until,"Event outside range");
            Sha=a[15];Shuffle=Data.Numbers(a[18]);
            Data.Require(a[17]==net.RouteHash&&Shuffle.Length==net.Order.Length&&new HashSet<int>(Shuffle).SetEquals(net.Order),"Layout mismatch");
            var file=Path.Combine(root,Name+".txt");
            Data.Require(Data.Digest(file)==Sha,"Demand hash mismatch");
            var requests=new List<Trip>();
            int last=-1;
            foreach(var r in Data.Rows(file,false)){
                var trip=new Trip(Data.Num(r[0]),Data.Num(r[1]));
                Data.Require(trip.Depart>=last&&trip.Depart<1140&&trip.Pattern>=0&&trip.Pattern<net.Paths.Length,"Invalid demand");
                requests.Add(trip);last=trip.Depart;
            }
            Data.Require(requests.Count==Data.Num(a[16]),"Dropped request");
            Demand=requests.ToArray();
        }
        public bool Event(int t){return t>=Onset&&t<Until;}
    }
}
