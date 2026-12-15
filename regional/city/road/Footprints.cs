using System;
using System.IO;
using System.Collections.Generic;
using UnityEngine;

namespace TidalCity {
    internal sealed partial class Export {
        private struct Shape {
            internal int id,root;
            internal Vector3 center,forward,size;
            internal bool target;
        }
        private readonly List<Shape> bodies=new List<Shape>(100);
        private readonly HashSet<int> affected=new HashSet<int>();
        private StreamWriter footprints;
        private void Footprint(int id,Vehicle v,Vector3 point,Quaternion rotation,Vector3 size,bool target){
            int root=(v.m_leadingVehicle==0?id:v.GetFirstVehicle((ushort)id));
            if(v.m_cargoParent!=0)root=v.m_cargoParent;
            var f=rotation*Vector3.forward;
            float horizontal=Mathf.Sqrt(f.x*f.x+f.z*f.z);
            if(horizontal<.001f)return;
            var fp=new Shape{id=id,root=root,center=point,size=size,forward=f/horizontal,target=target};
            bodies.Add(fp);
            if(target)affected.Add(root);
        }
        // Pairwise evaluation after movement. Does not participate in control,
        // nor can a clear pairwise screen override a veto from the guard.
        private void ExportNeighbours(){
            if(affected.Count==0)return;
            foreach(var a in bodies){
                bool close=affected.Contains(a.root);
                if(!close){
                    foreach(var b in bodies){
                        if(!affected.Contains(b.root))continue;
                        float reach=10f+.5f*(a.size.magnitude+b.size.magnitude);
                        if((a.center-b.center).sqrMagnitude<=reach*reach){close=true;break;}
                    }
                }
                if(close)footprints.WriteLine(tick+","+state+","+a.id+","+a.root+","+(a.target?1:0)+","+
                    (affected.Contains(a.root)?1:0)+","+V(a.center)+","+F(a.forward.x)+","+F(a.forward.z)+","+V(a.size));
            }
        }
    }
}
