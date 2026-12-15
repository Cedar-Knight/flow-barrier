// Launcher for this game's unsaved local experiment only. No input, no desktop switch.
// A non-UI child must confirm the new desktop before we even start the player.
using System;
using System.IO;
using System.Text;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Threading;

internal static class CityDesktop {
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
    struct Startup {
        public int size;
        public string reserved, desktop, title;
        public int x, y, width, height, charsX, charsY, fill, flags;
        public short showWindow, reservedSize;
        public IntPtr reserved2, input, output, error;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct Child { public IntPtr process, thread; public uint pid, tid; }
    delegate bool Visitor(IntPtr window,IntPtr data);
    [DllImport("user32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern IntPtr CreateDesktopW(string name,IntPtr device,IntPtr mode,uint flags,uint access,IntPtr security);
    [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr desktop);
    [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint thread);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern bool GetUserObjectInformationW(IntPtr handle,int key,StringBuilder value,int size,out int needed);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern bool CreateProcessW(string exe,StringBuilder command,IntPtr sa,IntPtr ta,bool inherit,
        uint flags,IntPtr env,string dir,ref Startup si,out Child process);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32.dll")] static extern uint WaitForSingleObject(IntPtr handle,uint ms);
    [DllImport("kernel32.dll")] static extern bool GetExitCodeProcess(IntPtr proc,out uint code);
    [DllImport("user32.dll",SetLastError=true)] static extern bool EnumDesktopWindows(IntPtr desktop,Visitor visitor,IntPtr data);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint pid);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("kernel32.dll")] static extern void SetLastError(uint code);
    static string Name(IntPtr desktop){
        var s=new StringBuilder(256); int n;
        if(desktop==IntPtr.Zero||!GetUserObjectInformationW(desktop,2,s,512,out n)) throw new Win32Exception();
        return s.ToString();
    }
    static int Count(IntPtr desktop,uint pid,bool visible){
        int count=0;
        Visitor cb=delegate(IntPtr hwnd, IntPtr data){
            uint owner; GetWindowThreadProcessId(hwnd,out owner);
            if(owner==pid && (!visible||IsWindowVisible(hwnd))) count++;
            return true;
        };
        // On the legacy CLR the last native error survives previous calls, including
        // on a newly-created desktop which has no top-level windows yet.
        SetLastError(0);
        if(!EnumDesktopWindows(desktop,cb,IntPtr.Zero)){
            int err=Marshal.GetLastWin32Error();
            if(err!=0)throw new InvalidOperationException("Window inventory error "+err);
        }
        return count;
    }
    static Child Launch(string desktop,string exe,string args){
        var si=new Startup {size=Marshal.SizeOf(typeof(Startup)),desktop=desktop,flags=1,showWindow=0};
        Child pi;
        if(!CreateProcessW(exe,new StringBuilder("\""+exe+"\" "+args),IntPtr.Zero,IntPtr.Zero,false,
                0x08000000,IntPtr.Zero,Path.GetDirectoryName(exe),ref si,out pi))throw new Win32Exception();
        CloseHandle(pi.thread);
        return pi;
    }
    [MTAThread]
    static int Main(string[] args){
        try{return Run(args);}
        catch(Exception e){
            var os=e as Win32Exception;
            Console.Error.WriteLine(e.GetType().Name+" "+(os==null?e.Message:os.NativeErrorCode.ToString())+" "+e.StackTrace);
            return 11;
        }
    }
    static int Run(string[] args){
        CultureInfo.DefaultThreadCurrentCulture=CultureInfo.InvariantCulture;
        IntPtr here=GetThreadDesktop(GetCurrentThreadId());
        if(args.Length==2&&args[0]=="check")return Name(here)==args[1]?0:4;
        if(args.Length!=2||!File.Exists(Path.Combine(args[0],"Cities.exe")))return 2;
#if TIDAL_DEV_TRIAL
        if(args[1]!="Dev"&&args[1]!="Plan")return 6;
        string root,command;
        long limit;
        string mode="Graphics";
        DevTrial.Resolve(out root,out command,out limit);
        if(args[1]=="Plan"){Console.WriteLine(limit+" "+command);return 0;}
#endif
        string key="TidalCity_"+Guid.NewGuid().ToString("N");
        // Create-window, enumerate and read access on this process' own object.
        IntPtr lab=CreateDesktopW(key,IntPtr.Zero,IntPtr.Zero,0,0x43,IntPtr.Zero);
        if(lab==IntPtr.Zero)throw new Win32Exception();
        try{
            if(Name(lab)!=key||Name(here)==key)throw new InvalidOperationException("Not isolated");
            var test=Launch(key,typeof(CityDesktop).Assembly.Location,"check "+key);
            uint exit;
            bool ok=WaitForSingleObject(test.process,12000)==0&&GetExitCodeProcess(test.process,out exit)&&exit==0;
            CloseHandle(test.process);
            if(!ok || Count(here,test.pid,false)>0 || Count(lab,test.pid,false)>0)throw new InvalidOperationException("Desktop check failed");
            Console.WriteLine("Verified a separate Windows desktop without switching the input desktop.");
            GameAudio.Test();
#if TIDAL_DEV_TRIAL
            if(Process.GetProcessesByName("Cities").Length!=0)return 5;
#else
            if(args[1]=="Test")return 0;
            string root=Environment.GetEnvironmentVariable("TIDAL_CITY");
            if(root==null||!File.Exists(Path.Combine(root,"lab.txt"))||!File.Exists(Path.Combine(root,"survey.txt"))||
                File.Exists(Path.Combine(root,"survey.log"))||Process.GetProcessesByName("Cities").Length!=0)return 5;
            string mode=args[1];
            if(mode!="Graphics"&&mode!="Batch"&&mode!="Headless")return 6;
            string flags=mode=="Graphics"?"":mode=="Batch"?"-batchmode ":"-batchmode -nographics ";
            // End the game's own switches before adding the Unity player switches.
            string command="-screen-fullscreen 0 -screen-width 1280 -screen-height 720 -logFile \""+
                Path.Combine(root,"player.log")+"\" -- -noaudio "+flags;
            long limit=File.Exists(Path.Combine(root,"film.txt"))?4520000:
                File.Exists(Path.Combine(root,"extended.txt"))?1900000:1120000;
#endif
            using(var log=new StreamWriter(new FileStream(Path.Combine(root,"isolation.csv"),FileMode.CreateNew,FileAccess.Write,FileShare.Read))){
                log.WriteLine("ms,pid,lab_windows,lab_visible,interactive_windows,foreground,cpu_ms,working_mb");
                var pi=Launch(key,Path.Combine(args[0],"Cities.exe"),command);
                Console.WriteLine("Dedicated "+mode+" Cities.exe PID "+pi.pid);
                var time=Stopwatch.StartNew(); bool failed=false,stop=false; long flush=-1000;
                try{
                    var audio=new GameAudio(pi.pid,root);
                    using(audio)
                    using(var proc=Process.GetProcessById((int)pi.pid)){
                        bool warned=false;
                        try {
                            while(WaitForSingleObject(pi.process,0)==258){
                                audio.Await(time.ElapsedMilliseconds<18000?40:200);
                                if(WaitForSingleObject(pi.process,0)!=258)break;
                                audio.Poll();
                                uint owner;
                                GetWindowThreadProcessId(GetForegroundWindow(),out owner);
                                int local=Count(here,pi.pid,false);
                                int privateWindows=Count(lab,pi.pid,false);
                                int shown=Count(lab,pi.pid,true);
                                bool focus=owner==pi.pid;
                                if(local>0||focus||audio.Failed)failed=true;
                                var ms=time.ElapsedMilliseconds;
                                try {
                                    proc.Refresh();
                                    log.WriteLine("{0},{1},{2},{3},{4},{5},{6:F1},{7:F1}",ms,pi.pid,privateWindows,shown,local,focus?1:0,
                                        proc.TotalProcessorTime.TotalMilliseconds,proc.WorkingSet64/1048576d);
                                }catch(InvalidOperationException){if(proc.HasExited)break;throw;}
                                if(ms-flush>=1000){log.Flush();flush=ms;}
                                if(!stop&&(failed||ms>limit)){
                                    File.WriteAllText(Path.Combine(root,"stop.txt"),"stop"); stop=true;
                                }
                                if(!warned&&ms>limit+160000){
                                    warned=failed=true;
                                    Console.Error.WriteLine("Review the dedicated session. Keeping this PID muted until exit.");
                                }
                            }
                            if(WaitForSingleObject(pi.process,0)!=0)throw new Win32Exception();
                        } finally {
                            // A log or window-monitor exception must never unmute
                            // a running experiment. Keep servicing new sessions.
                            if(WaitForSingleObject(pi.process,0)==258){
                                try{File.WriteAllText(Path.Combine(root,"stop.txt"),"stop");}
                                catch(Exception e){Console.Error.WriteLine("Stop request failed "+e.GetType().Name);}
                                while(WaitForSingleObject(pi.process,100)==258)audio.Poll();
                            }
                            audio.ProcessEnded();
                        }
                    }
                    if(audio.Failed)failed=true;
                    if(!GetExitCodeProcess(pi.process,out exit))throw new Win32Exception();
                    Console.WriteLine("Game exited "+exit+" after "+time.ElapsedMilliseconds+" ms. Isolation or sound failure="+failed);
                    return failed?7:exit==0?0:8;
                }finally{CloseHandle(pi.process);}
            }
        }finally{CloseDesktop(lab);}
    }
}
