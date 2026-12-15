using System;
using System.IO;
using System.Globalization;
using ColossalFramework;
namespace TidalCity {
    public sealed partial class Host {
        internal static readonly CultureInfo Inv=CultureInfo.InvariantCulture;
        internal static volatile int FirstGameFrame;
#if CITY_RGB
        private CityEyes eyes;
#endif
        partial void StartScene(){
#if CITY_RGB
            if(Mode=="Camera")eyes=new CityEyes();
#endif
            PrepareStreet();
#if CITY_CURB
            if(!CitiesHarmony.API.HarmonyHelper.IsHarmonyInstalled)throw new Exception("Local CitiesHarmony is not ready");
            Frontage.Start(Current);
#endif
            PrepareReplay();
        }
        partial void TickScene(SimulationManager sm){
#if CITY_RGB
            if(eyes!=null)eyes.Frame();
#endif
            DrawReplay();
        }
        partial void CloseScene(){
#if CITY_CURB
            Frontage.Stop();
#endif
#if CITY_RGB
            if(eyes!=null)eyes.Dispose();
#endif
            EndReplay();
        }
        partial void PrepareReplay();
        partial void DrawReplay();
        partial void EndReplay();
    }
    internal sealed partial class Export {
#if CITY_PHASES
        private Ends phasesAtEnds;
#endif
        partial void SetupSite(){
            Host.FirstGameFrame=(int)Singleton<SimulationManager>.instance.m_currentFrameIndex;
            OpenStreetFiles();
            SurveyBuildings();
#if CITY_PHASES
            phasesAtEnds=new Ends(street);
#endif
        }
        partial void SampleSite(){
#if CITY_PHASES
            phasesAtEnds.Step(tick);
#endif
            StreetStep();
#if CITY_FILM && CITY_RAIL
            // Publish after rail state, scans and action captions are all complete.
            Host.PublishedTick=tick;
#endif
        }
        partial void StopSite(){
            EndConditions();
#if CITY_PHASES
            if(phasesAtEnds!=null)phasesAtEnds.Dispose();
#endif
            CloseStreetFiles();
        }
    }
}
