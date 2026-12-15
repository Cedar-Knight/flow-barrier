"""Reuse the existing visibility passes on selected road-camera readbacks.

Compile only in the separate label experiment. No buffers or code are added
to the sensor process. The normal pacing and ranking builds omit this class.
"""
from pathlib import Path
CITY=Path(__file__).resolve().parents[1]
STAGE=CITY.parents[1]/'build/regional/city/depth'
SOURCE=CITY.parent/'vision/game/Station.cs'

def compose():
    source=SOURCE.read_text(encoding='utf-8')
    def part(a,b):
        if source.count(a)!=1 or source.count(b)!=1:raise ValueError((a,b))
        low=source.index(a)
        return source[low:source.index(b,low)]
    view=part('    internal sealed class View {','    public sealed class Station')
    header=part('using System;','namespace TidalOptics {')
    fields=part('        private readonly Dictionary<int,int> labels=', '        internal void Setup(View v')
    files=part('            string dir=Host.FileAt(spec.Key);','            rt=new RenderTexture(')
    material=part('            var shader=Shader.Find(', '            lens=gameObject.AddComponent<Camera>();')
    verify=part('            var second=new GameObject("Tidal / alignment audit");','            lens.enabled=true;')
    body=part('        private struct Life{','        private void OnPreCull(){')
    readers=part('        private void Read(FileStream output){','        private void OnPostRender(){')
    draw=part('                RenderTexture.active=rt;\n                GL.sRGBWrite=false;',
              '                last=at;')
    close=part('            if(poses!=null)poses.Close();','            if(rt!=null){rt.Release();')
    return header+'namespace TidalCity {\n'+view+'''
    internal sealed class LensProof {
        private static readonly Dictionary<int,LensProof> bank=new Dictionary<int,LensProof>();
        private int index,seen,totalUses;
        private readonly View spec;
        private readonly Texture2D pixels;
        private Camera lens,checkCamera;
        private RenderTexture rt,color,checkRT;
        private Transform transform {get{return lens.transform;}}
        private ToneMapping meter;
        private Action<RenderTexture,RenderTexture> light;
        private FileStream frames,instances,isolated,atlas,checks;
        private StreamWriter poses,clock,models,join;
        private Material ink;
        private const int CompareInterval=1;
        private int proof=-1;
        private float refTimer,offset;
        private uint refIndex;
        private static void Destroy(UnityEngine.Object v){UnityEngine.Object.Destroy(v);}
''' + fields + '''
        private LensProof(Pose p,Camera camera){
            lens=camera;
            spec=new View("truth-"+p.slot+","+p.segment+",5000,8,"+P(p.anchor)+","+P(p.forward)+","+
                F(OpticalPipe.Mount)+","+F(OpticalPipe.Pitch)+","+F(OpticalPipe.Fov)+",0,0,12,0,0");
            pixels=new Texture2D(View.W,View.H,TextureFormat.RGB24,false);
            offset=0;
''' + files + '''
            join=Table(dir,"join.csv","frame,block,site,index,t,unity");
''' + material + verify + '''
        }
        internal static void Accepted(Pose p,Camera camera,double tick,byte[] original,RenderTexture depth,
            RenderTexture display,ToneMapping exposure,Action<RenderTexture,RenderTexture> tone){
            if(p.block!=1||p.slot<0||p.slot>=5)throw new Exception("Unexpected label test");
            if(p.index%6!=1)return;
            LensProof entry;
            if(!bank.TryGetValue(p.slot,out entry))bank.Add(p.slot,entry=new LensProof(p,camera));
            entry.lens=camera;entry.rt=depth;entry.color=display;entry.meter=exposure;entry.light=tone;
            entry.Sample(p,tick,original);
        }
        private void Sample(Pose pose,double tick,byte[] original){
            if(original.Length!=View.W*View.H*3||pose.index!=1+6*index)throw new Exception("Missing RGB sample");
            var manager=Singleton<SimulationManager>.instance;
            refIndex=manager.m_referenceFrameIndex;refTimer=manager.m_referenceTimer;
            if((Vector3.Distance(transform.position,spec.Start+spec.Up*spec.Height)>.003f)||
               Mathf.Abs(lens.fieldOfView-spec.Fov)>.001f)throw new Exception("Unmatched calibration");
            // RGB is already sent to the worker. Only this local script
            // sees scene depth, object identity and the extra renders.
            frames.Write(original,0,original.Length);
            bool linear=GL.sRGBWrite;
            var previous=RenderTexture.active;
            try{
                GetScene();
''' + draw + '''
                join.WriteLine(index+","+pose.block+","+pose.slot+","+pose.index+","+tick.ToString("R",Host.Inv)+","+Time.frameCount);
                index++;
                if(index%32==0){join.Flush();clock.Flush();poses.Flush();}
            }finally{
                GL.sRGBWrite=linear;
                RenderTexture.active=previous;
            }
        }
''' + body + readers + '''
        internal static void Finish(){
            foreach(var item in bank.Values)item.Close();
            bank.Clear();
        }
        private void Close(){
            Host.Log("Depth check "+spec.Key+" RGB="+index+" independent="+(proof+1)+" draws="+totalUses);
            if(join!=null)join.Close();
''' + close + '''
            if(checkCamera!=null)Destroy(checkCamera.gameObject);
        }
    }
}
'''

if __name__=='__main__':
    STAGE.mkdir(parents=True,exist_ok=True)
    (STAGE/'LensProof.cs').write_text(compose(),encoding='utf8',newline='\n')
