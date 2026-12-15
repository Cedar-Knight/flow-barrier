// Survey road access from the disposable city's stock building records.
// Evaluation and static siting only. Never part of a camera observation.
using System.IO;
using ColossalFramework;

namespace TidalCity {
    internal sealed partial class Export {
        private void SurveyBuildings(){
            if(Host.Mode!="Street")return;
            int count=0;
            var records=Singleton<BuildingManager>.instance.m_buildings.m_buffer;
            using(var file=Open("buildings")){
                file.WriteLine("building,access,ai,service,subservice,x,y,z,angle,width,length,road");
                for(int i=1;i<records.Length;i++){
                    var b=records[i];
                    if((b.m_flags&(Building.Flags.Created|Building.Flags.Deleted))!=Building.Flags.Created)continue;
                    var info=b.Info;
                    if(info==null||info.m_class==null||info.m_buildingAI==null)continue;
                    file.WriteLine(i+","+b.m_accessSegment+","+info.m_buildingAI.GetType().Name+","+
                        info.m_class.m_service+","+info.m_class.m_subService+","+V(b.m_position)+","+
                        F(b.m_angle)+","+info.m_cellWidth+","+info.m_cellLength+","+
                        b.FindSegment(ItemClass.Service.Road,ItemClass.SubService.None,ItemClass.Layer.Default));
                    count++;
                }
            }
            Host.Log("Stock building access records="+count);
        }
    }
}
