"""Run the compiled closure expressions from three builds against a rejected run.

The reference test replays the first complete return and the following vote.
Changing an earlier closure would change the traffic. No later trip times are
inferred. Exhaustively check direction, targets, cancellation and phase offsets.
"""
from pathlib import Path
import csv
import json
import os
import re
import subprocess
from generate import ROOT,BASE,RENEWED,HERE,sha

EVIDENCE=HERE/'evidence'
CASES=EVIDENCE/'rejected'
SIGHT=ROOT/'build/regional/sight'


def read(name):
    with (CASES/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def expression(directory):
    path=directory/'RoadRun.cs'
    found=re.findall(r'^ +if\((a\.close<0 && a.current!=a.target[^\n]*)\) \{$',
                     path.read_text(encoding='utf8'),flags=re.M)
    only,=found
    return only,sha(path)


def main():
    changes=read('changes');commands=read('decisions')
    facts=changes[1]
    t=int(facts['opened'])+1
    assert t==int(changes[2]['closed'])==5084 and int(changes[3]['closed'])==5630
    before=[q for q in commands if int(q['frame'])<t][-1]
    after=[q for q in commands if int(q['frame'])>t][0]
    width=int(facts['new'])
    assert int(before['frame'])==4992 and int(before['target'])==3 and width==2
    assert int(after['frame'])==5120 and int(after['target'])==width
    target=int(before['target'])
    root=RENEWED/'gate-check'
    root.mkdir(exist_ok=True)
    outputs={}
    templates=[
        ('pilot',BASE/'regional/show/src'),('guarded',RENEWED/'regional/show/src'),
        ('optical',SIGHT/'generated'),('counters',SIGHT/'counter-source')]
    for name,folder in templates:
        flag,source=expression(folder)
        modes=2 if name in ('pilot','guarded') else 1
        source_text="""
using System;
sealed class Test {
    public int current,target,close;
    static class Detectors { public const int Interval=128; }
    const int Interval=128;
    static bool Gate(Test a,int time,bool entryRule,bool cancel){
        return EXPRESSION;
    }
    public static void Main(){
        var a=new Test();
        int checkedCount=0,wrong=0;
        bool entry=false;
        int stale=0;
        for(int j=0;j<MODES;j++){
            entry=j>0;
            for(int tick=0;tick<256;tick++)
              for(int w=1;w<=3;w++)
               for(int to=1;to<=3;to++)
                for(int busy=-1;busy<=3;busy++)
                 foreach(bool cancel in new[]{false,true}){
                    a.current=w;a.close=busy;a.target=to;
                    bool expected=busy<0&&w!=to&&(cancel||tick%(entry?256:128)==0);
                    bool actual=Gate(a,tick,entry,cancel);
                    if(expected!=actual)wrong++;
                    checkedCount++;
                 }
        }
        a.current=WIDTH;a.close=-1;a.target=TARGET;
        for(int t=START;t<STOP;t++)if(Gate(a,t,false,false))stale++;
        a.target=WIDTH;
        if(Gate(a,STOP,false,false))throw new Exception("Unexpected action");
        Console.WriteLine(checkedCount+","+wrong+","+stale);
    }
}""".replace('MODES',str(modes)).replace('EXPRESSION',flag).replace('WIDTH',str(width)).replace('TARGET',str(target)).replace('START',str(t)).replace('STOP',after['frame'])
        program=root/(name+'.cs')
        program.write_text(source_text,encoding='ascii',newline='\n')
        exe=root/(name+'.exe')
        compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
        subprocess.run([str(compiler),'/nologo','/target:exe','/optimize+','/out:'+str(exe),str(program)],check=True)
        tested,wrong,stale=map(int,subprocess.check_output([str(exe)],text=True).strip().split(','))
        assert tested==23040*modes
        if name=='pilot':assert wrong>0 and stale==int(after['frame'])-t
        else:assert wrong==0 and stale==0
        outputs[name]=dict(road_run=source,condition=flag,checks=tested,disagreement=wrong,
                           stale_eligible_ticks=stale,harness=sha(program))
        print(name,tested,wrong,stale)
    result=dict(inputs={p.name:sha(p) for p in CASES.glob('*.csv')},candidate=t,prior=before,next=after,checks=outputs)
    note=EVIDENCE/'regression.json'
    if note.exists():assert json.loads(note.read_text('ascii'))==result
    else:note.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n',encoding='ascii',newline='\n')


if __name__=='__main__':main()
