// Only the original background development launchers use this branch.
// Release players never link it. Keep each mod's marker and resolution.
using System;
using System.IO;
using System.Globalization;

internal static class DevTrial {
    private static string Get(string key){
        return Environment.GetEnvironmentVariable(key);
    }
    internal static void Resolve(out string directory,out string command,out long limit){
        string selected=Get("TIDAL_DEV_TRIAL");
        string marker,version=null;
        switch(selected){
          case "TIDAL_STUDY_OUTPUT":marker="armed.txt";limit=5100000;break;
          case "TIDAL_OBSERVER":marker="survey.txt";limit=1120000;break;
          case "TIDAL_OPTICS":marker="batch.txt";limit=5040000;break;
          case "TIDAL_BARRIER":marker="launch.txt";version="TidalBarrier.v2";limit=1730000;break;
          case "TIDAL_SIGHT":marker="launch.txt";version="TidalSight.v3";limit=2660000;break;
          default:throw new InvalidOperationException("Unknown development profile");
        }
        foreach(var name in new[]{"TIDAL_STUDY_OUTPUT","TIDAL_OBSERVER","TIDAL_OPTICS","TIDAL_BARRIER","TIDAL_SIGHT","TIDAL_CITY"}){
            if(name!=selected&&!String.IsNullOrEmpty(Get(name)))throw new InvalidOperationException("Conflicting mod context");
        }
        string source=Get(selected);
        if(String.IsNullOrEmpty(source)||!Path.IsPathRooted(source))throw new InvalidOperationException("Missing development folder");
        directory=Path.GetFullPath(source);
        string request=Path.Combine(directory,marker);
        if(!File.Exists(request)||new FileInfo(request).Length==0||
           (version!=null&&File.ReadAllText(request).Trim()!=version))throw new InvalidOperationException("Missing test marker");
        foreach(var file in new[]{"player.log","sound.csv","isolation.csv","audio-ok.txt","stop.txt"})
            if(File.Exists(Path.Combine(directory,file)))throw new InvalidOperationException("Reused run directory");
        int w=Int32.Parse(Get("TIDAL_DEV_WIDTH"),CultureInfo.InvariantCulture);
        int h=Int32.Parse(Get("TIDAL_DEV_HEIGHT"),CultureInfo.InvariantCulture);
        if(w<1||h<1)throw new InvalidOperationException("Invalid test resolution");
        command="-screen-fullscreen 0 -screen-width "+w+" -screen-height "+h+
            " -logFile \""+Path.Combine(directory,"player.log")+"\" -- -noaudio ";
    }
}
