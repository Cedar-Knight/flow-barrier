using System;
using System.Collections.Generic;
using ColossalFramework.UI;

namespace TidalCity {
    // Scoped to the two private capture modes. Suppress the appearance
    // of the tutorial and scenario prompts without answering any dialogs.
    internal sealed class Backdrop : IDisposable {
        private readonly Dictionary<UIComponent,float> hidden=new Dictionary<UIComponent,float>();
        private void Fade(UIComponent c){
            if(!hidden.ContainsKey(c))hidden.Add(c,c.opacity);
            c.opacity=0;
        }
        internal void Keep(UIView view,UIPanel panel,bool live){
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
        }
    }
}
