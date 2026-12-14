// Only anonymous site statistics and the two current widths cross this stream.
// No filesystem, engine or simulator assemblies. Local use by SUMO and replay checks.
using System;
using System.Globalization;
using System.Threading;
using TidalDecision;

internal static class Bridge {
    static int I(string x){return int.Parse(x,CultureInfo.InvariantCulture);}
    static double F(string x){return double.Parse(x,CultureInfo.InvariantCulture);}
    static double[] Values(string x){return Array.ConvertAll(x.Split(','),F);}
    public static int Main(){
        Thread.CurrentThread.CurrentCulture=CultureInfo.InvariantCulture;
        string line;
        PairController controller=null;
        int n=0;
        while((line=Console.ReadLine())!=null){
            if(line=="END")return 0;
            string[] fields=line.Split(' ');
            if(fields[0]=="INIT"){
                if(fields.Length!=5)throw new ArgumentException("Controller initialization");
                double[] storage=Values(fields[3]);
                controller=new PairController(storage,Values(fields[4]),I(fields[1]),I(fields[2]));
                n=storage.Length+3;
                Console.WriteLine("OK");
                continue;
            }
            if(controller==null||fields.Length<2)throw new ArgumentException("Anonymous field expected");
            var moments=new Moment[n,2];
            var used=new bool[n,2];
            for(int i=2;i<fields.Length;i++){
                string[] row=fields[i].Split(',');
                if(row.Length!=8)throw new ArgumentException("Site dimensions");
                int site=I(row[0]),d=I(row[1]);
                if(used[site,d])throw new ArgumentException("Repeated site");
                used[site,d]=true;
                moments[site,d]=Moment.Read(F(row[2]),F(row[3]),F(row[4]),F(row[5]),F(row[6]),F(row[7]));
            }
            controller.Observe(moments,I(fields[0]),I(fields[1]));
            Pulse a=controller.West,b=controller.East;
            Console.WriteLine("{0},{1},{2:F5},{3:F5},{4:F5},{5:F5},{6:F5},{7:F5},{8:F5},{9:F5},{10},{11}",
                a.Wanted,b.Wanted,a.Forward.Fill,b.Forward.Fill,a.Forward.Pressure,a.Backward.Pressure,
                b.Forward.Pressure,b.Backward.Pressure,a.Forward.Confidence,b.Forward.Confidence,
                a.Forward.Alert||a.Backward.Alert?1:0,b.Forward.Alert||b.Backward.Alert?1:0);
        }
        return 0;
    }
}
