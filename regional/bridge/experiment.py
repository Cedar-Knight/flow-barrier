"""Generate a separate, paired game probe. Do not edit the locked study."""
from __future__ import annotations
from pathlib import Path
import argparse
import hashlib
import json
import math

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
VISION=HERE.parent/'vision'
WORK=ROOT/'build/regional/bridge'
STAGE=WORK/'probe'
RUNROOT=WORK/'captures'
OUT=HERE/'evidence'
LOCK=HERE/'layout.json'
COUNT=512


def ensure(q,note):
    if not q:raise ValueError(note)


def digest(p):
    m=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):m.update(b)
    return m.hexdigest()


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def put(p,s):
    valid=s.replace('\r','').rstrip()+'\n'
    p.parent.mkdir(exist_ok=True,parents=True)
    if p.exists():ensure(p.read_bytes()==valid.encode('utf8'),'different staging file '+str(p))
    else:p.write_text(valid,encoding='utf8',newline='\n')


def change(s,old,new,times=1):
    ensure(s.count(old)==times,'harness no longer matches the locked source '+old)
    return s.replace(old,new)


def overlay():
    h=(VISION/'game/Host.cs').read_text(encoding='utf8')
    s=(VISION/'game/Station.cs').read_text(encoding='utf8')
    ps=(VISION/'capture.ps1').read_text(encoding='utf-8-sig')
    for old,new in [
        ('public sealed class Host :','public sealed partial class Host :'),
        ('now-start>4800f','now-start>900f'),
        ('if(worker!=null&&worker.Error!=null)', 'if(second!=null&&second.Error!=null)throw new Exception(second.Error);\n                if(worker!=null&&worker.Error!=null)'),
        ('spec=new View(rows[index]);','spec=new View(rows[index]);\n                    PairSettings();'),
        ('worker.Setup(spec,rig.m_camera);','worker.Setup(spec,rig.m_camera);\n                    PairStart();'),
        ('}else if(stage==4&&worker.Finished){','}else if(stage==4&&worker.Finished){\n                    PairStop();')]:
        h=change(h,old,new)
    h=change(h,'if(worker!=null)worker.Stop();','if(second!=null)second.Stop();if(worker!=null)worker.Stop();',2)
    s=change(s,'public sealed class Station :','public sealed partial class Station :')
    s=change(s,'actors.Clear();tiles=0;',"""actors.Clear();tiles=0;
            if(primaryView!=null){PartnerScene();}
            else{
            snapshot.Clear();
            captured=Time.frameCount;""")
    s=change(s,'Add(i,info,buffer[i]','Record(i,info,buffer[i]')
    s=change(s,'Add(i,parked[i].Info','Record(i,parked[i].Info')
    s=change(s,'            FrameInfo=index+','            }\n            FrameInfo=index+')
    ps=change(ps,r"..\..\build\regional\vision",r"..\captures")
    ps=change(ps,'5100000','1080000')
    return {'game/Host.cs':h,'game/Station.cs':s,'game/Paired.cs':(HERE/'Paired.cs').read_text(encoding='utf8'),
            'capture.ps1':ps}


def layout():
    # Prespecify one adjustment before recording new sequences. Resolve pitch
    # analytically so the road point at 25 m retains its vertical image location.
    model=read(VISION/'locked.json')
    ensure(model['choice']=='units02','frozen model')
    for key,sha in model['source'].items():ensure(digest(VISION/key)==sha,'model source '+key)
    lines=(VISION/'plans/dam.txt').read_text(encoding='ascii').splitlines()
    known={a.split(',')[0]:a.split(',') for a in lines[1:]}
    items=[]
    sequence=[lines[0]]
    for site,alias,reverse in [('dam03','spanA',False),('dam05','spanB',True),('dam02','side',False)]:
        base=known[site].copy()
        if site=='dam02':base[10:]=known['dam05'][10:]
        base[0]=alias+'High'
        base[2]=str(COUNT)
        other=base.copy()
        other[0]=alias+'Low'
        other[10]='5.5'
        delta=math.degrees(math.atan(5.5/25)-math.atan(float(base[10])/25))
        other[11]=f'{float(base[11])+delta:.6f}'
        for values in (base,other):
            h,a,f=map(float,values[10:13])
            ensure(5<=h<=10 and 10<a<30,'mount')
            for z in (20,30):
                e=math.degrees(math.atan(h/z))-a
                ensure(abs(e)<f/2-4,'gate near frame edge')
        pairs=[','.join(x) for x in (base,other)]
        sequence.extend(pairs[::-1] if reverse else pairs)
        items.append(dict(id=alias,location=site,high=base[0],low=other[0],first=other[0] if reverse else base[0],
                          segment=int(base[1]),height=float(base[10]),pitch=float(base[11]),
                          lower=float(other[10]),tilt=float(other[11]),hour=int(base[15]),rain=float(base[16])))
    materials=overlay()
    artifacts={k:hashlib.sha256((v.replace('\r','').rstrip()+'\n').encode('utf8')).hexdigest()
               for k,v in materials.items()}
    stages=['experiment.py','Paired.cs','protocol.md','observe.py','assess.py','recheck.py']
    pinned={k:digest(HERE/k) for k in stages}
    inputs={k:digest(VISION/k) for k in ('game/Host.cs','game/Station.cs','capture.ps1','plans/dam.txt','locked.json','line_watch.py')}
    return dict(kind='post-test read-only paired render',batch=sequence,pairs=items,images=COUNT*len(items)*2,
                protocol=pinned,base=inputs,artifact=artifacts,device='cpu',threads=4,
                settings=model['candidates'][model['choice']]['settings'],
                weights=model['candidates'][model['choice']]['weights'])


def validate():
    config=read(LOCK)
    ensure(config==layout(),'bridge follow-up drift')
    return config


def stage(preview):
    files=overlay()
    target=WORK/'dry-run' if preview else STAGE
    if not preview:
        config=validate()
        put(target/'plan.txt','\n'.join(config['batch']))
    for name,body in files.items():
        put(target/name,body)
    print('Independent paired harness ready',target)


if __name__=='__main__':
    opt=argparse.ArgumentParser(description=__doc__)
    opt.add_argument('--dry',action='store_true')
    opt.add_argument('--lock',action='store_true')
    q=opt.parse_args()
    if q.lock:
        ensure(not q.dry and not LOCK.exists(),'layout already fixed')
        ensure(not list(RUNROOT.glob('*/capture.log')),'data collection already started')
        put(LOCK,json.dumps(layout(),allow_nan=False,ensure_ascii=True,indent=2,sort_keys=True))
    stage(q.dry)
