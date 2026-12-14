using System;
using System.IO;
using ColossalFramework;
using ColossalFramework.UI;
using ICities;

namespace TidalBarrier {
    public sealed partial class TidalMod {
        // Optional native entry from the main menu when the user enables this
        // mod in the Content Manager. No per-frame hook on ordinary cities.
        public void OnSettingsUI(UIHelperBase helper){SettingsButton(helper);}
        internal static UIButton SettingsButton(UIHelperBase helper){
            UIButton entry=null;
            entry=helper.AddButton("载入分节护栏演示（退出演示时关闭游戏）",delegate {
                if(Host.Armed)return;
                if(!Singleton<LoadingManager>.exists || Singleton<LoadingManager>.instance.m_currentlyLoading ||
                   Singleton<LoadingManager>.instance.m_applicationQuitting ||
                   UnityEngine.SceneManagement.SceneManager.GetActiveScene().name!="IntroScreen"){
                    if(entry!=null)entry.text="请回到主菜单再开始演示，当前城市不会被替换";
                    return;
                }
                try{
                    string root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"TidalBarrier");
                    string target=Path.Combine(Path.Combine(root,"Runs"),DateTime.Now.ToString("yyyyMMdd-HHmmss-fff"));
#if SHOW_TEST
                    if(MenuSmoke.Output!=null)target=MenuSmoke.Output;
                    else
#endif
                    {
                        if(Directory.Exists(target))throw new IOException("Directory exists");
                        Directory.CreateDirectory(target);
                        File.WriteAllText(Path.Combine(target,"launch.txt"),"TidalBarrier.v2");
                    }
                    Activate(target,true);
                }catch(Exception e){
                    if(entry!=null)entry.text="无法开始演示 / "+e.Message;
                }
            }) as UIButton;
            return entry;
        }
    }
}
