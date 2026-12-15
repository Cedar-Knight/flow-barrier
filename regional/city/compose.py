"""Build a separate lab from the existing passive observer without editing the original."""
from pathlib import Path
import hashlib
import json

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
OUT=BASE/'build/regional/city/generated'

def change(s,old,new):
    if s.count(old)!=1: raise RuntimeError(f"Observer template mismatch: {old}")
    return s.replace(old,new)

def expand(file,s):
    s=s.replace("TidalProbe","TidalCity").replace("TIDAL_OBSERVER","TIDAL_CITY")
    if file=="Host":
        s=s.replace('Read-only road survey','City laboratory').replace('local survey launcher','dedicated city launcher')
        s=s.replace('Tidal read-only survey','Tidal City laboratory')
        s=change(s,'public sealed class Host','public sealed partial class Host')
        s=change(s,'now-start>1000f||','now-start>LabLimit||')
        s=change(s,'duration>32768','duration>LabMaxTicks')
        s=change(s,'worker=new Export(duration);','StartLab();\n                    worker=new Export(duration);')
        s=change(s,'sm.SelectedSimulationSpeed=3;','sm.SelectedSimulationSpeed=LabSpeed;')
        s=change(s,'if(sm.SimulationPaused)sm.SimulationPaused=false;', 'UpdateLab(sm);')
        s=change(s,'if(worker!=null&&worker.Finished){End();return;}','if(worker!=null&&worker.Finished){if(FinishLab())End();return;}')
        s=change(s,'Log("Exit dedicated survey");','StopLab();\n            Log("Exit dedicated survey");')
        s=change(s,'OnApplicationQuit(){if(worker!=null)worker.Stop();}', 'OnApplicationQuit(){if(worker!=null)worker.Stop();StopLab();}')
    elif file=="Export":
        s=change(s,'Finished=true;', 'Finished=true;\n                CloseLab();')
        s=change(s,'if(++tick<0)return;', '''if(++tick<0){PrimeConditions();return;}
                    if(!Measure(now))return;''')
        s=change(s,'}catch(Exception e){Host.Log("ERROR "+e);Stop();}', '''}catch(Exception e){Host.Log("ERROR "+e);Stop();}
                finally{RecordCost();}''')
    return s

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    report={}
    for file in sorted((HERE.parent/'probe').glob('*.cs')):
        target=OUT/file.name
        target.write_text(expand(file.stem,file.read_text(encoding='utf8')),encoding='utf8',newline='\n')
        report[file.name]=[hashlib.sha256(p.read_bytes()).hexdigest() for p in (file,target)]
    if set(report)!={'Export.cs','Host.cs','Network.cs'} or set(report)!={p.name for p in OUT.glob('*.cs')}:
        raise RuntimeError('Unknown observer sources')
    (OUT/'manifest.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n',encoding='ascii')

if __name__=='__main__': main()
