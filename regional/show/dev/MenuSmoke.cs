#if SHOW_TEST
using System;
using ColossalFramework;
using ColossalFramework.UI;
using UnityEngine;

namespace TidalBarrier {
    public sealed class MenuSmoke : MonoBehaviour {
        internal static string Output;
        private float since;
        internal static void Prepare(string folder){
            if(Output!=null)return;
            Output=folder;
            Host.Folder=folder;
            var go=new GameObject("Tidal menu test");
            DontDestroyOnLoad(go);
            go.AddComponent<MenuSmoke>();
        }
        private void Start(){since=Time.realtimeSinceStartup;Host.Log("MENU smoke test started");}
        private void Update(){
            if(Time.realtimeSinceStartup<since+12||!Singleton<LoadingManager>.exists||
               Singleton<LoadingManager>.instance.m_currentlyLoading||UIView.GetAView()==null)return;
            try{
                var panel=UIView.GetAView().AddUIComponent(typeof(UIPanel)) as UIPanel;
                panel.size=new Vector2(900f,180f);
                var entry=TidalMod.SettingsButton(new UIHelper(panel));
                if(entry==null)throw new Exception("No native menu button");
                Host.Log("MENU button "+entry.text);
                entry.SimulateClick();
                if(!Host.Armed)throw new Exception("Native entry did not launch: "+entry.text);
                Destroy(panel.gameObject);
            }catch(Exception ex){Host.Log("MENU failed "+ex);Application.Quit();}
            Destroy(gameObject);
        }
    }
}
#endif
