// Test the real mixer interface using an isolated child, never a user process.
// Signed PCM samples are identically zero. SND_NODEFAULT prevents fallbacks.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;

internal static class QuietFixture {
    [DllImport("winmm.dll",EntryPoint="PlaySoundW",ExactSpelling=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool Play([In] byte[] wave, IntPtr module, uint flags);

    private static int Child(){
        byte[] wave;
        using(var m=new MemoryStream()){
            using(var w=new BinaryWriter(m)){
                const int bytes=88200;
                w.Write(0x46464952);w.Write(bytes+36);w.Write(0x45564157);
                w.Write(0x20746d66);w.Write(16);w.Write((short)1);w.Write((short)1);
                w.Write(44100);w.Write(88200);w.Write((short)2);w.Write((short)16);
                w.Write(0x61746164);w.Write(bytes);w.Write(new byte[bytes]);
                wave=m.ToArray();
            }
        }
        for(int i=0;i<2;i++){
            Thread.Sleep(380);
            if(!Play(wave,IntPtr.Zero,0x0004|0x0002))return 6;
        }
        return 0;
    }
    [MTAThread]
    static int Main(string[] args){
        Environment.ExitCode=1;
        if(args.Length==1&&args[0]=="child")return Child();
        if(args.Length!=1||Directory.Exists(args[0]))return 3;
        Directory.CreateDirectory(args[0]);
        var si=new ProcessStartInfo(Assembly.GetExecutingAssembly().Location,"child");
        si.UseShellExecute=false;si.CreateNoWindow=true;si.WindowStyle=ProcessWindowStyle.Hidden;
        using(var child=Process.Start(si)){
            var lease=new GameAudio((uint)child.Id,args[0]);
            using(lease){
                while(!child.HasExited){lease.Await(25);if(!child.HasExited)lease.Poll();}
                child.WaitForExit();
                lease.ProcessEnded();
                File.WriteAllText(Path.Combine(args[0],"exited.txt"),child.Id.ToString());
            }
            if(lease.Failed||child.ExitCode!=0)return 5;
        }
        return 0;
    }
}
