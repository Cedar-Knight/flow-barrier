// Core Audio guard. Only single-process rendering sessions owned by the process
// returned by this launcher's CreateProcess call qualify. Never touch an endpoint
// volume, a capture stream, a shared session, or another game/session.
using System;
using System.ComponentModel;
using System.IO;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Diagnostics;
using System.Threading;

// Core Audio calls this on its own worker thread. Signal only. Enumeration,
// ownership checks, muting and journal writes all run on our launcher thread.
[ComVisible(true),Guid("641DD20B-4D41-49CC-ABA3-174B9477BB08"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface ICitySessionNotice {
    [PreserveSig] int OnSessionCreated(IntPtr session);
}
[ComVisible(true),ClassInterface(ClassInterfaceType.None)]
public sealed class CitySessionNotice : ICitySessionNotice {
    internal readonly AutoResetEvent signal=new AutoResetEvent(false);
    public int OnSessionCreated(IntPtr ignored){
        try{signal.Set();}catch(ObjectDisposedException){}
        return 0;
    }
}

internal sealed class GameAudio : IDisposable {
    [ComImport,Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class DeviceEnumerator {}
    [ComImport,Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Devices {void EnumAudioEndpoints(int flow,uint state,out ListDevices result);}
    [ComImport,Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ListDevices {void GetCount(out uint n);void Item(uint index,out Device result);}
    [ComImport,Guid("D666063F-1587-4E43-81F1-B948E807363F"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Device {void Activate(ref Guid type,uint context,IntPtr parameters,[MarshalAs(UnmanagedType.IUnknown)] out object service);}
    [ComImport,Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Manager {
        void NotUsed1();void NotUsed2();void GetSessionEnumerator(out Sessions result);
        void RegisterSessionNotification([MarshalAs(UnmanagedType.Interface)] ICitySessionNotice receiver);
        void UnregisterSessionNotification([MarshalAs(UnmanagedType.Interface)] ICitySessionNotice receiver);
    }
    [ComImport,Guid("E2F5BB11-0570-40CA-ACDD-3AA01277DEE8"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Sessions {void GetCount(out int count);void GetSession(int i,[MarshalAs(UnmanagedType.IUnknown)] out object session);}
    [ComImport,Guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Control {
        void GetState(out int state);
        void Name();void SetName();void Icon();void SetIcon();void Group();void SetGroup();void Register();void Unregister();
        void SessionId();void GetSessionInstanceIdentifier([MarshalAs(UnmanagedType.LPWStr)]out string key);
        [PreserveSig] int GetProcessId(out uint pid);
    }
    [ComImport,Guid("87CE5498-68D6-44E5-9215-6DA47EF883D8"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Volume {
        void UnusedSetLevel();void GetMasterVolume(out float value);
        void SetMute([MarshalAs(UnmanagedType.Bool)]bool value,ref Guid context);
        void GetMute([MarshalAs(UnmanagedType.Bool)]out bool value);
    }
    [ComImport,Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface Meter {void GetPeakValue(out float value);}
    private sealed class Lease {
        internal Volume gain;
        internal bool before;
        internal bool changed;
        internal int idx;
    }
    readonly Dictionary<string,Lease> sessions=new Dictionary<string,Lease>();
    readonly Devices outputs=(Devices)new DeviceEnumerator();
    readonly CitySessionNotice notice=new CitySessionNotice();
    readonly List<Manager> watched=new List<Manager>();
    bool listening;
    int wakeups;
    readonly uint pid;
    readonly StreamWriter log;
    readonly string dir;
    readonly Stopwatch watch=Stopwatch.StartNew();
    long next;
    int scans;
    int confirmed;
    bool complete;
    Guid token=Guid.NewGuid();
    public bool Failed;
    public GameAudio(uint game,string root){
        pid=game; dir=root;
        if(game!=0){
            log=new StreamWriter(Path.Combine(root,"sound.csv"));
            log.WriteLine("ms,pid,action,session,original_muted,muted,session_level,peak");
            log.AutoFlush=true;
        }
    }
    static void Free(object com){if(com!=null)Marshal.ReleaseComObject(com);}
    public static void Test(){
        using(var probe=new GameAudio(0,null)){
            probe.Scan();
            if(probe.watched.Count==0)throw new InvalidOperationException("No output to monitor");
        }
    }
    public void Await(int timeout){
        if(notice.signal.WaitOne(timeout)){
            wakeups++;
            next=0;
        }
    }
    void Record(string task,Lease lease,bool muted,float level,float peak){
        log.WriteLine("{0},{1},{2},{3},{4},{5},{6:F6},{7:F8}",watch.ElapsedMilliseconds,pid,task,lease.idx,
            lease.before?1:0,muted?1:0,level,peak);
    }
    bool Inspect(object rcw){
        var control=(Control)rcw;
        uint owner;
        // A multi-process session returns a nonzero success code. Do not change it.
        if(control.GetProcessId(out owner)!=0||pid==0||owner!=pid)return false;
        int state;control.GetState(out state);
        if(state==2)return false;
        string key;control.GetSessionInstanceIdentifier(out key);
        Lease lease;
        bool fresh=!sessions.TryGetValue(key,out lease);
        var gain=(Volume)rcw;
        bool now;gain.GetMute(out now);
        if(fresh){
            lease=new Lease{gain=gain,before=now,idx=sessions.Count};
            sessions.Add(key,lease);
        }
        bool applied=!now;
        if(applied){
            gain.SetMute(true,ref token);
            lease.changed=true;
            gain.GetMute(out now);
        }
        float level,peak=-1;
        gain.GetMasterVolume(out level);
        var meter=rcw as Meter;
        if(meter!=null)meter.GetPeakValue(out peak);
        Record(fresh?"attach":applied?"reapply":"sample",lease,now,level,peak);
        if(!now)Failed=true;else confirmed++;
        return fresh;
    }
    void Scan(){
        confirmed=0;
        ListDevices devices;
        outputs.EnumAudioEndpoints(0,1,out devices);
        try{
            uint count; devices.GetCount(out count);
            for(uint i=0;i<count;i++){
                Device device;devices.Item(i,out device);
                object service=null;
                Sessions list=null;
                try{
                    Guid iid=typeof(Manager).GUID;
                    device.Activate(ref iid,23,IntPtr.Zero,out service);
                    ((Manager)service).GetSessionEnumerator(out list);
                    if(!listening){
                        var listener=(Manager)service;
                        listener.RegisterSessionNotification(notice);
                        watched.Add(listener);
                        service=null;
                    }
                    int n;list.GetCount(out n);
                    for(int j=0;j<n;j++){
                        object s;list.GetSession(j,out s);
                        bool keep=false;
                        try{keep=Inspect(s);}finally{if(!keep)Free(s);}
                    }
                }finally{Free(list);Free(service);Free(device);}
            }
            listening=true;scans++;
            if(pid!=0&&confirmed>0&&!Failed){
                string f=Path.Combine(dir,"audio-ok.txt");
                if(!File.Exists(f))File.WriteAllText(f,pid.ToString());
                else File.SetLastWriteTimeUtc(f,DateTime.UtcNow);
            }
        }finally{Free(devices);}
    }
    public void Poll(){
        if(complete)return;
        if(watch.ElapsedMilliseconds<next)return;
        if(File.Exists(Path.Combine(dir,"quiet-end.txt"))){
            // Keep the per-process mute throughout teardown. The Unity in-process
            // listener stays paused as the audio objects are being destroyed.
            string player=Path.Combine(dir,"player.log");
            if(File.Exists(player)){
                try{
                    using(var f=new FileStream(player,FileMode.Open,FileAccess.Read,FileShare.ReadWrite)){
                        f.Seek(Math.Max(0,f.Length-16384),SeekOrigin.Begin);
                        using(var reader=new StreamReader(f)){
                            if(reader.ReadToEnd().Contains("Simulation terminated")){Restore();return;}
                        }
                    }
                }catch(IOException){}
            }
        }
        try{Scan();}catch(Exception e){
            log.WriteLine(watch.ElapsedMilliseconds+","+pid+",error,-1,-1,-1,-1,"+e.HResult);
            Failed=true;
        }
        next=watch.ElapsedMilliseconds+(watch.ElapsedMilliseconds<18000&&sessions.Count==0?35:180);
    }
    void Restore(){
        if(complete)return;
        complete=true;
        foreach(var pair in sessions){
            var s=pair.Value;
            try{
                if(s.changed)s.gain.SetMute(s.before,ref token);
                bool actual;s.gain.GetMute(out actual);
                float level;s.gain.GetMasterVolume(out level);
                Record("restore",s,actual,level,-1);
                if(actual!=s.before)Failed=true;
            }catch(Exception e){
                log.WriteLine(watch.ElapsedMilliseconds+","+pid+",restore_error,"+s.idx+",-1,-1,-1,"+e.HResult);
                Failed=true;
            }finally{Free(s.gain);}
        }
        if(log!=null)log.WriteLine(watch.ElapsedMilliseconds+","+pid+",end,"+sessions.Count+",-1,-1,-1,"+scans);
    }
    public void Dispose(){
        Restore();
        if(log!=null){
            log.Dispose();
            File.WriteAllText(Path.Combine(dir,"notices.csv"),"listeners,wakeups\n"+watched.Count+","+wakeups+"\n");
            if(sessions.Count==0)Failed=true;
        }
        foreach(var channel in watched){
            try{channel.UnregisterSessionNotification(notice);}catch(COMException){Failed=true;}
            finally{Free(channel);}
        }
        notice.signal.Close();Free(outputs);
    }
}
