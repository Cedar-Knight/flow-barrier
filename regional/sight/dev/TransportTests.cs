using System;
using System.IO;
using System.Globalization;
using System.Threading;

namespace TidalSight {
    internal static class Host {
        internal static readonly CultureInfo Inv=CultureInfo.InvariantCulture;
        internal static string Folder;
        internal static string FileAt(string file){return Path.Combine(Folder,file);}
        internal static void Log(string message){Console.WriteLine(message);}
        private static void Wait(OpticalPipe p,int site,int i){
            var start=DateTime.UtcNow;
            while(p.Error==null&&(!p.Ready||!p.Available(site))&&(DateTime.UtcNow-start).TotalSeconds<45)
                Thread.Sleep(2);
            if(!p.Ready||!p.Available(site)||p.Error!=null)throw new Exception(p.Error??"No response");
            if(i>=0&&p.Image(1,site).Index!=i)throw new Exception("Missing observation");
        }
        internal static void Main(string[] argv){
            Folder=Path.GetFullPath(argv[0]);
            if(Directory.Exists(Folder))throw new Exception("Run in fresh folder");
            Directory.CreateDirectory(Folder);
            File.WriteAllText(FileAt("lens.txt"),"2\n0.28\n0.09\n");
            string[] settings=File.ReadAllLines(Path.Combine(argv[1],"mount.csv"));
            int n=int.Parse(argv[2]);
            using(var p=new OpticalPipe())
            using(var stream=File.OpenRead(Path.Combine(argv[1],"rgb.raw"))){
                Wait(p,0,-1);
                int total=0;
                for(int i=0;i<n;i++){
                    var raw=new byte[640*360*3];
                    if(stream.Read(raw,0,raw.Length)!=raw.Length)throw new Exception("Frame count");
                    var items=settings[i+1].Split(',');
                    if(!p.Offer(1,0,i,double.Parse(items[1],Inv),float.Parse(items[5],Inv),raw))throw new Exception("Not accepted");
                    if(!p.Offer(1,1,i,double.Parse(items[1],Inv),float.Parse(items[5],Inv),raw))throw new Exception("Second camera");
                    Wait(p,0,i);Wait(p,1,i);
                    var first=p.Image(1,0);var second=p.Image(1,1);
                    total+=first.Rects.Length/5;
                    for(int k=0;k<17;k++)if(first.Total.Values[k]!=second.Total.Values[k])throw new Exception("Staggered totals");
                    if(first.Rects.Length!=second.Rects.Length||p.Totals(2,0)!=null)throw new Exception("Camera cross-talk");
                }
                Console.WriteLine("Two camera packets "+(n*2)+" boxes per eye "+total);
                if(total==0)throw new Exception("No detections");
            }
        }
    }
}
