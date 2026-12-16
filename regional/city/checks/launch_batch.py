"""Serial, non-interactive experiments only. Windows process and audio ownership stay in Run.ps1."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import time

CITY=Path(__file__).resolve().parents[1]
ROOT=CITY.parents[1]
RUNS=ROOT/'build/regional/city/runs'
OPS=RUNS.parent/'ops'
LAUNCH=CITY/'Run.ps1'
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)


def require(ok,reason):
    if not ok:raise ValueError(reason)


def name(value):
    require(type(value) is str and re.fullmatch('[A-Za-z0-9_][A-Za-z0-9_-]{0,39}',value) and
            not re.fullmatch(r'CON|NUL|AUX|PRN|COM[1-9]|LPT[1-9]',value,re.I),'Invalid trial name')
    return value


def unique(pairs):
    result={}
    for k,v in pairs:
        require(k not in result,'Repeated JSON key '+k)
        result[k]=v
    return result


def arguments(label,params,compile_only):
    # Derive spelling/types from the single existing PowerShell interface.
    source=LAUNCH.read_text(encoding='utf-8-sig').split('$ErrorActionPreference',1)[0]
    valid={k:t for t,k in re.findall(r'\[(string|int|switch)\]\$(\w+)',source)}
    for k in ('Name','CompileOnly','Capture','Compare','Overview','Breakdown','Scene','Game','Workshop'):
        valid.pop(k,None)
    require(type(params) is dict and params.get('Mode') in ('Base','Clock','Street','Camera'),
            'Explicit mode required. Interactive modes are disabled.')
    require('Frames' in params and 'Player' in params,'Set Frames and Player')
    command=['powershell.exe','-NoProfile','-NonInteractive','-WindowStyle','Hidden','-File',str(LAUNCH),'-Name',name(label)]
    for k,v in params.items():
        require(k in valid,'Unsupported batch argument '+k)
        if valid[k]=='switch':
            require(type(v) is bool,'Boolean expected for '+k)
            if v:command.append('-'+k)
        else:
            if valid[k]=='int':require(type(v) is int,'Integer expected for '+k)
            else:require(type(v) is str and re.fullmatch('[A-Za-z0-9,]+',v),'Invalid option '+k)
            command.extend(('-'+k,str(v)))
    if compile_only:command.append('-CompileOnly')
    return command


def plan(path,mode):
    spec=json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=unique)
    require(type(spec) is dict and set(spec)<=set(('runs','pairs','depth')),'Unexpected plan fields')
    for k in ('runs','pairs','depth'):require(type(spec.get(k,[])) is list,k+' must be a list')
    live=mode in ('run','compile')
    jobs={}
    folded=set()
    for j in spec.get('runs',[]):
        if live:
            require(type(j) is dict and set(j)=={'name','params'},'Expected named trial parameters')
            key=name(j['name'])
            params=j['params']
            arguments(key,params,mode=='compile')
            require(not (RUNS/key).exists(),'Existing trial. Use replay or a new label: '+key)
        else:
            key=name(j)
            params=None
        if key in jobs:require(jobs[key]==params,'Different settings for '+key)
        else:require(key.lower() not in folded,'Ambiguous Windows label '+key)
        jobs[key]=params
        folded.add(key.lower())
    pairs=[]
    destinations=set()
    for pair in spec.get('pairs',[]):
        require(type(pair) is list and len(pair)==2,'Expected [control, trial]')
        a,b=map(name,pair)
        require(a!=b and a in jobs and b in jobs,'Pair missing distinct arms')
        if (a,b) in pairs:continue
        require((b,a) not in pairs and b+'-'+a not in destinations,'Conflicting pair')
        if live:
            x,y=jobs[a],jobs[b]
            require(x['Mode'] in ('Base','Street') and all(x.get(k)==y.get(k) for k in
                ('Mode','Frames','Player','Speed','Site','Dry','Reverse','EndSignals','Gap','Request','Hold','Drop','Eligibility')),
                'Mismatched pair settings')
            if x['Mode']=='Street':require(x.get('Shadow') and not y.get('Shadow'),'Control first')
        destinations.add(b+'-'+a)
        pairs.append((a,b))
    depth=list(dict.fromkeys(name(v) for v in spec.get('depth',[])))
    require(not live or not depth,'Use replay for archived depth references')
    require(jobs or depth,'Empty plan')
    return jobs,pairs,depth


def observe(lines,state):
    for line in lines:
        hit=re.search(r'\b(COMPLETE )?tick=(\d+) (?:(?:n|identities)=|clock only)',line)
        if hit:
            t=int(hit[2])
            require('complete' not in state and not state.get('exit'),'Data after survey completion')
            require(t>=state.get('tick',-1),'Survey clock regressed')
            state['tick']=t
            if hit[1]:state['complete']=t
        if 'Exit dedicated survey' in line:
            require(not state.get('exit'),'Repeated exit marker')
            state['exit']=True
        if any(key in line for key in ('ERROR','INTERRUPTED','Optics fault')):
            state.setdefault('fault',line.strip()[:280])


def status(folder):
    state={}
    with (folder/'survey.log').open(encoding='utf-8-sig') as f:observe(f,state)
    goal=int((folder/'survey.txt').read_text().splitlines()[1])
    require(not state.get('fault') and state.get('exit') and state.get('complete')==goal,
            'Incomplete survey '+folder.name+' '+str(state))
    return state


def read_more(log,offset):
    """Retry a locked log read only. Never repeat a simulation on a read error."""
    for delay in (0,.25,1,3):
        if delay:time.sleep(delay)
        try:
            with log.open('rb') as f:
                f.seek(offset)
                part=f.read()
                part=part[:part.rfind(b'\n')+1]
                return part.decode('utf-8-sig').splitlines(),offset+len(part)
        except FileNotFoundError:
            if offset:raise
            return [],offset
        except PermissionError:
            if delay==3:raise


def monitor(proc,folder,limit,progress):
    start=time.monotonic()
    offset=0
    state={}
    last=None
    while True:
        try:proc.wait(timeout=10)
        except subprocess.TimeoutExpired:pass
        elapsed=time.monotonic()-start
        try:
            lines,offset=read_more(folder/'survey.log',offset)
            observe(lines,state)
        except (OSError,ValueError) as exc:state.setdefault('fault',str(exc))
        if elapsed>=limit:state['timeout']=True
        if (state.get('fault') or state.get('timeout')) and proc.returncode is None and folder.is_dir():
            # Only the dedicated launcher can end a game. Let it guard mute through shutdown.
            try:
                with (folder/'stop.txt').open('x',encoding='ascii') as f:f.write('stop')
            except FileExistsError:pass
            except OSError as exc:state['stop_error']=str(exc)
        if state!=last:
            progress.write(json.dumps(dict(elapsed_s=round(elapsed,1),**state))+'\n')
            progress.flush()
            last=state.copy()
        if proc.returncode is not None:break
    require(not state.get('timeout') and not state.get('fault') and proc.returncode==0,
            'Check guarded launch, exit '+str(proc.returncode)+' '+str(state))
    return status(folder)


def launch(label,params,out,compile_only):
    folder=RUNS/label
    require(not folder.exists(),'Refusing to overwrite a run')
    cmd=arguments(label,params,compile_only)
    with (out/(label+'.launch.log')).open('xb') as trace:
        options=dict(cwd=ROOT,stdout=trace,stderr=subprocess.STDOUT,creationflags=FLAGS,stdin=subprocess.DEVNULL)
        if compile_only:
            subprocess.run(cmd,check=True,timeout=240,**options)
            return
        with (out/(label+'.progress.jsonl')).open('x',encoding='utf8') as progress:
            with subprocess.Popen(cmd,**options) as proc:
                limit=4520 if params.get('Film') else 1900 if (params['Frames']>32768 or
                    params['Mode']=='Camera' and params.get('CaptureRate',0) and params['Frames']>=12288) else 1120
                monitor(proc,folder,limit+180,progress)
    require((folder/'lab.txt').read_text().splitlines()[0]==params['Mode'] and
            int((folder/'survey.txt').read_text().splitlines()[1])==params['Frames'],'Launch option mismatch')
    require(not (folder/'stop.txt').exists(),'Stop requested. Check the dedicated launcher.')
