using System;
using System.Collections.Generic;
using ColossalFramework;
using ColossalFramework.UI;

namespace TidalCity {
    // Scoped to the two private capture modes. Suppress the appearance
    // of the tutorial and scenario prompts without answering any dialogs.
    internal sealed class Backdrop : IDisposable {
        // The stock tutorial animates a separate highlight after normal UI
        // opacity updates. Use the transient scene flag, never SavedBool.
        private GuideManager guides;
        private bool originalGuideState;
        private void PauseTutorials(){
            if(!Singleton<GuideManager>.exists)return;
            var current=Singleton<GuideManager>.instance;
            if(current==null)return;
            if(current!=guides){
                RestoreTutorials();
                guides=current;
                originalGuideState=current.TutorialDisabled;
                Host.Log("Replay tutorials paused, previous="+originalGuideState);
            }
            if(!current.TutorialDisabled)current.TutorialDisabled=true;
        }
        private void RestoreTutorials(){
            if(guides!=null){
                guides.TutorialDisabled=originalGuideState;
                Host.Log("Replay tutorials restored="+guides.TutorialDisabled);
            }
            guides=null;
        }
        private readonly Dictionary<UIComponent,float> hidden=new Dictionary<UIComponent,float>();
        private void Fade(UIComponent c){
            if(!hidden.ContainsKey(c))hidden.Add(c,c.opacity);
            c.opacity=0;
        }
        internal void Keep(UIView view,UIPanel panel,bool live){
            PauseTutorials();
            foreach(var c in view.GetComponentsInChildren<UIComponent>()){
                if(c==null||c==panel||c.parent!=null||!c.isActiveAndEnabled||c.transform.parent!=panel.transform.parent||
                   !c.isVisible)continue;
                bool bar=c.name=="TSBar"||c.name=="ThumbnailBar";
                if(live&&bar)continue;
                if(c.opacity>=.001f)Fade(c);
                if(!bar)continue;
                // Some status widgets have their own alpha. Never present
                // the paused backing city's live balances as replay values.
                foreach(var w in c.GetComponentsInChildren<UIComponent>())
                    if(w!=null&&w!=c&&w.isActiveAndEnabled&&w.opacity>=.001f)Fade(w);
            }
        }
        public void Dispose(){
            foreach(var item in hidden)if(item.Key!=null)item.Key.opacity=item.Value;
            hidden.Clear();
            RestoreTutorials();
        }
    }
}
