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
            string[] settings=File.ReadAllLines(Path.Combine(argv[1],"mount.csv"));
            int n=int.Parse(argv[2]);
            int workers=argv.Length>3?int.Parse(argv[3]):1;
            int count=argv.Length>4?int.Parse(argv[4]):2;
            int threads=argv.Length>5?int.Parse(argv[5]):2;
            File.WriteAllText(FileAt("workers.txt"),workers.ToString(Inv));
            File.WriteAllText(FileAt("device.txt"),argv.Length>6?argv[6]:"cpu");
            File.WriteAllText(FileAt("lens.txt"),threads+"\n0.28\n0.09\n");
            using(var p=new OpticalPipe())
            using(var stream=File.OpenRead(Path.Combine(argv[1],"rgb.raw"))){
                Wait(p,0,-1);
                int total=0;
                var timer=System.Diagnostics.Stopwatch.StartNew();
                for(int i=0;i<n;i++){
                    var raw=new byte[640*360*3];
                    if(stream.Read(raw,0,raw.Length)!=raw.Length)throw new Exception("Frame count");
                    var items=settings[i+1].Split(',');
                    for(int j=0;j<count;j++){
                        if(!p.Offer(1,j,i,double.Parse(items[1],Inv),float.Parse(items[5],Inv),raw))throw new Exception("Not accepted");
                    }
                    for(int j=0;j<count;j++)Wait(p,j,i);
                    var first=p.Image(1,0);
                    total+=first.Rects.Length/5;
                    for(int j=1;j<count;j++){
                        var second=p.Image(1,j);
                        for(int k=0;k<17;k++)if(first.Total.Values[k]!=second.Total.Values[k])throw new Exception("Staggered totals");
                        if(first.Rects.Length!=second.Rects.Length||p.Totals(2,j)!=null)throw new Exception("Camera cross-talk");
                    }
                }
                Console.WriteLine(count+" cameras, "+workers+" workers, "+threads+" threads, "+(n*count)+" frames, "+total+" boxes per eye, "+(timer.Elapsed.TotalMilliseconds/n).ToString("F2",Inv)+" ms per batch");
                if(total==0)throw new Exception("No detections");
            }
        }
    }
}
