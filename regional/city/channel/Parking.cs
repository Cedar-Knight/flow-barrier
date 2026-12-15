#if CITY_CURB_FREEZE
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Threading;
using ColossalFramework;
using HarmonyLib;
using UnityEngine;

namespace TidalCity {
    // Temporary curb access trial. Refuse a new parking offer on this side
    // of this strip. Existing parked records, their owners, and all accepted
    // paths are never modified. Native code handles the alternative search.
    internal static class Parking {
        private static MethodInfo native,guard;
        private static volatile Alignment map;
        private static volatile bool freeze;
        private static int offers,declined,existing;
        internal static int Declined {get{return Interlocked.CompareExchange(ref declined,0,0);}}
        internal static int Offers {get{return Interlocked.CompareExchange(ref offers,0,0);}}
        internal static int Existing {get{return Interlocked.CompareExchange(ref existing,0,0);}}
        internal static bool Inside(Vector3 v){
            var site=map;if(site==null)return false;
            var d=v-site.middle;
            // Curb limits are tied to the road, independent of rail travel.
            float z=d.z-Alignment.Setback;
            return Mathf.Abs(d.x)<=144f&&Mathf.Abs(d.y)<=4&&z>=4.2f&&z<=8f;
        }
        public static void Redirect(ushort ignoreParked,Vector3 parkPos,ref bool __result){
            if(!__result||!Inside(parkPos))return;
            if(ignoreParked!=0){Interlocked.Increment(ref existing);return;}
            Interlocked.Increment(ref offers);
            if(!freeze)return;
            __result=false;
            Interlocked.Increment(ref declined);
        }
        internal static void Prepare(Harmony api,Street street){
            if(!File.Exists(Host.FileAt("curb-freeze.txt"))||!File.Exists(Host.FileAt("rail.txt")))
                throw new Exception("Curb experiment out of scope");
            map=new Alignment(street);
            native=typeof(PassengerCarAI).GetMethod("FindParkingSpaceRoadSide",
                BindingFlags.Static|BindingFlags.NonPublic|BindingFlags.Public|BindingFlags.Instance);
            guard=typeof(Parking).GetMethod("Redirect",BindingFlags.Public|BindingFlags.Static);
            if(native==null||guard==null||native.ReturnType!=typeof(bool))
                throw new MissingMethodException("Parking offer");
            var p=native.GetParameters();
            if(p.Length!=8||p[0].Name!="ignoreParked"||p[5].Name!="parkPos"||
                p[0].ParameterType!=typeof(ushort)||p[5].ParameterType!=typeof(Vector3).MakeByRefType())
                throw new MissingMethodException("Unknown parking inputs");
            api.Patch(native,postfix:new HarmonyMethod(guard));
        }
        internal static void Toggle(bool on){
            if(freeze==on||map==null)throw new Exception("Curb interval");
            freeze=on;
        }
        internal static bool Closed {get{return freeze;}}
        internal static void Stop(Harmony api){
            freeze=false;map=null;
            if(native!=null&&guard!=null)api.Unpatch(native,guard);
            File.WriteAllText(Host.FileAt("curb-stopped.txt"),"released");
        }
    }
    internal sealed partial class Export {
        private StreamWriter parkedLog;
        private HashSet<int> previouslyParked=new HashSet<int>(),currentParked=new HashSet<int>();
        private int arrivals,departures;
        private void BeginCurb(){
            parkedLog=Open("curb");
            parkedLog.WriteLine("tick,state,blocked,offers,declined,existing,present,added,removed");
        }
        private void CountCurb(bool scan){
            if(Parking.Closed!=(state!=Street.Base))throw new Exception("Curb activation mismatch");
            if(tick>1){
                foreach(int id in currentParked)if(!previouslyParked.Contains(id))arrivals++;
                foreach(int id in previouslyParked)if(!currentParked.Contains(id))departures++;
            }
            if(scan||tick==1){
                parkedLog.WriteLine(tick+","+state+","+(Parking.Closed?1:0)+","+Parking.Offers+","+Parking.Declined+","+
                    Parking.Existing+","+currentParked.Count+","+arrivals+","+departures);
                if(tick%512==0)parkedLog.Flush();
            }
            var temp=previouslyParked;
            previouslyParked=currentParked;
            currentParked=temp;
            currentParked.Clear();
        }
    }
}
#endif
