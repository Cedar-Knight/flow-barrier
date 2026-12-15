// A TM:PE reverse search grows from the destination. Do not let it expand
// upstream past a controlled position during the drain. This changes no
// lane, path unit, vehicle, direction, or stop line used by existing drivers.
using System;
using System.IO;
using System.Reflection;
using System.Threading;
using ColossalFramework;
using HarmonyLib;

namespace TidalCity {
    internal static class Admission {
        private static MethodInfo search,rule;
        private static ushort[] planned;
        private static volatile ushort[] closed;
        private static int blocked;
        internal static int Denials { get{return Interlocked.CompareExchange(ref blocked,0,0);} }
        internal static bool Enabled { get{return planned!=null;} }
        internal static bool Holding { get{return closed!=null;} }
        public static bool CanEnter(PathUnit.Position target){
            var map=closed;
            if(map==null||map[target.m_segment]!=target.m_lane+1)return true;
            Interlocked.Increment(ref blocked);
            return false;
        }
        internal static void Prepare(Harmony api,Street street){
            if(!File.Exists(Host.FileAt("drain.txt")))return;
            if(!File.Exists(Host.FileAt("gap.txt"))||!File.Exists(Host.FileAt("separate.txt"))||
                Host.Mode!="Street"||File.Exists(Host.FileAt("shadow.txt")))throw new Exception("Admission scope");
            var entries=new ushort[65536];
            foreach(var e in street.links){
                if(e.id==0||entries[e.id]!=0)throw new Exception("Duplicate admission point");
                entries[e.id]=(ushort)(e.slot+1);
            }
            var type=Type.GetType("TrafficManager.Custom.PathFinding.CustomPathFind, TrafficManager",true);
            search=type.GetMethod("AddBufferItem",BindingFlags.Instance|BindingFlags.NonPublic);
            rule=typeof(Admission).GetMethod("CanEnter",BindingFlags.Static|BindingFlags.Public);
            if(search==null||rule==null||search.ReturnType!=typeof(void))throw new MissingMethodException("Path extension");
            var p=search.GetParameters();
            if(p.Length<2||p[p.Length-1].Name!="target"||p[p.Length-1].ParameterType!=typeof(PathUnit.Position))
                throw new MissingMethodException("Missing path extension target");
            Singleton<PathManager>.instance.WaitForAllPaths();
            api.Patch(search,prefix:new HarmonyMethod(rule));
            planned=entries;
            Host.Log("Loan admission ready for "+street.links.Length+" search edges");
        }
        internal static void Start(Street street){
            if(!Enabled||Holding)throw new Exception("Invalid drain start");
            street.Verify(Street.Borrowed);
            Singleton<PathManager>.instance.WaitForAllPaths();
            Interlocked.Exchange(ref blocked,0);
            closed=planned;
        }
        internal static void End(Street street){
            if(!Holding)throw new Exception("No admission fence");
            street.Verify(Street.Reserved);
            Singleton<PathManager>.instance.WaitForAllPaths();
            closed=null;
        }
        internal static void Stop(Harmony api){
            closed=null;
            if(planned==null)return;
            api.Unpatch(search,rule);
            planned=null;
        }
    }
}
