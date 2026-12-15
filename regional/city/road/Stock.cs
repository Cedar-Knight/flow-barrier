using System;
using System.IO;
using ColossalFramework;
using UnityEngine;

namespace TidalCity {
    internal sealed partial class Export {
        // Independent, read-only census on both curbs, including junctions.
        // Capture the same parked slots before and after every transition.
        private StreamWriter streetStock;
        private int lastUpdate=-100;
        private void RecordStock(int offset){
            if(streetStock==null)return;
            var pool=Singleton<VehicleManager>.instance.m_parkedVehicles.m_buffer;
            string head=tick+","+offset+","+state+",";
            int count=0;
            for(int i=1;i<pool.Length;i++){
                var item=pool[i];
                if(((VehicleParked.Flags)item.m_flags&(VehicleParked.Flags.Created|VehicleParked.Flags.Deleted))!=VehicleParked.Flags.Created)continue;
                Vector3 p=item.m_position;
                if(p.x< -762||p.x> -388||p.z< -342||p.z> -298||p.y<281||p.y>291)continue;
                streetStock.WriteLine(head+i+","+item.m_infoIndex+","+item.m_ownerCitizen+","+V(p)+",0");
                count++;
            }
            streetStock.WriteLine(head+"0,0,0,0,0,0,"+count);
            streetStock.Flush();
        }
        private void AboutToChange(){
            if(streetStock==null)return;
            if(tick-lastUpdate<=32)throw new Exception("Stock inspection overlap");
            lastUpdate=tick;
            RecordStock(0);
        }
        private void ObserveStock(){
            if(streetStock==null)return;
            int elapsed=tick-lastUpdate;
            if(elapsed==1||elapsed==32)RecordStock(elapsed);
        }
    }
}
