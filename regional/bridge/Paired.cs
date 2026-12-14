// Only compiled by the optional diagnostic harness. One scene, two independent
// render targets. The shared pose snapshot is for reference labels exclusively.
using System;
using System.Collections.Generic;
using UnityEngine;

namespace TidalOptics {
    public sealed partial class Station {
        private struct Sample {
            internal int Vehicle,Model,Leader,Gate;
            internal VehicleInfo Info;
            internal Vector3 Position;
            internal Quaternion Rotation;
            internal Vehicle.Flags Flags;
            internal VehicleParked.Flags Parked;
        }
        private Station primaryView;
        private int captured=-1;
        private readonly List<Sample> snapshot=new List<Sample>();

        internal void Follow(Station first){
            if(first==null||first==this||first.primaryView!=null||primaryView!=null)
                throw new Exception("Expected two independent sensors");
            primaryView=first;
            lens.depth=first.lens.depth+1;
        }

        private void Record(int id,VehicleInfo info,int model,Vector3 position,Quaternion rotation,int leader,
                            Vehicle.Flags flags,int gate,VehicleParked.Flags parked){
            snapshot.Add(new Sample{Vehicle=id,Info=info,Model=model,Position=position,Rotation=rotation,
                Leader=leader,Flags=flags,Gate=gate,Parked=parked});
            Add(id,info,model,position,rotation,leader,flags,gate,parked);
        }

        private void PartnerScene(){
            if(Time.frameCount!=primaryView.captured || primaryView.refIndex!=refIndex ||
               primaryView.refTimer!=refTimer || primaryView.Error!=null)
                throw new Exception("Paired render clocks diverged");
            foreach(var a in primaryView.snapshot){
                Add(a.Vehicle,a.Info,a.Model,a.Position,a.Rotation,a.Leader,a.Flags,a.Gate,a.Parked);
            }
            if(actors.Count!=primaryView.actors.Count)throw new Exception("Mismatched candidate count");
        }
    }

    public sealed partial class Host {
        private View companion;
        private Station second;
        private void PairSettings(){
            if(++index>duration)throw new Exception("Unpaired sequence");
            companion=new View(rows[index]);
            if(companion.Segment!=spec.Segment||companion.Count!=spec.Count||companion.Every!=spec.Every||
               companion.Start!=spec.Start||companion.Along!=spec.Along||companion.Fov!=spec.Fov||
               companion.StartOffset!=spec.StartOffset||companion.EndOffset!=spec.EndOffset||
               companion.Hour!=spec.Hour||companion.Rain!=spec.Rain||companion.Fog!=spec.Fog||
               companion.Height==spec.Height||companion.Key==spec.Key)
                throw new Exception("Pair must differ in mount only");
        }
        private void PairStart(){
            var extra=new GameObject("Tidal / paired "+companion.Key);
            second=extra.AddComponent<Station>();
            second.Setup(companion,rig.m_camera);
            second.Follow(worker);
            Log("Paired "+spec.Key+" "+companion.Key);
        }
        private void PairStop(){
            if(second==null||!second.Finished||second.Error!=null)throw new Exception("Second view not synchronized");
            second.Stop();
            Destroy(second.gameObject);
            second=null;
            Log("Recorded "+companion.Key+" count="+companion.Count);
        }
    }
}
