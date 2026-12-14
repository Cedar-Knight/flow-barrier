"""Seal the paired cameras, run the original inference worker, then score."""
import argparse
import re
from trial import REG,CAPTURES,STAGE,PLAN,WORK,digest,read,put,locked,ensure,validate
import observe
import assess


def observations(name,cfg):
    base=WORK/name
    frames=base/'corpus'
    meta=read(base/'predictions/run.json')
    audit=read(frames/'audit'/(name+'.json'))
    ensure(meta['model']==cfg['weights'] and meta['kind']=='lens' and meta['device']=='cpu'
           and meta['threads']==4 and audit['layout']==digest(PLAN),'frozen model')
    ensure([x['key'] for x in meta['captures']]==audit['sealed'],'missing site')
    ensure(all(digest(REG/'vision'/p)==h for p,h in meta['code'].items()),'prediction sources')
    out=base/'tables'
    out.mkdir(exist_ok=True)
    content=[[],[],[]]
    for src in meta['captures']:
        key=src['key']
        data=read(frames/'score'/key/'summary.json')
        ensure(data['frames']==src['frames']==512 and src['sha_rgb']==data['sha_rgb'] and
               src['sha_mount']==digest(frames/'camera'/key/'mount.csv') and
               src['output']==digest(base/'predictions'/(key+'.npz')),'input integrity')
        events=assess.tables(frames,base/'predictions',key,assess.Settings(**cfg['settings']))
        print(key,'events',len(events[0]),'predicted',len(events[1]),flush=True)
        for rows,batch in zip(content,events,strict=True):rows.extend(batch)
    for key,columns,data in zip(('events','predictions','windows'),
                (assess.EVENT,assess.KEYS,assess.TIME),content,strict=True):
        path=out/(key+'.csv')
        if path.exists():
            prior=list(assess.rows(path))
            ensure(prior==[{k:str(row[k]) for k in columns} for row in data],'different table')
        else:assess.write(path,columns,data)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--start',choices=['seal','detect','packets','tables'],default='seal')
    a=p.parse_args()
    ensure(re.fullmatch(r'[a-zA-Z0-9_-]{1,28}',a.name),'invalid session')
    validate()
    cfg=locked()
    # Reuse the paired acquisition checks with a distinct data root, audit and plan.
    observe.STAGE,observe.WORK,observe.RUNROOT,observe.LOCK=STAGE,WORK,CAPTURES,PLAN
    if a.start=='seal':observe.seal(a.name,cfg)
    if a.start in ('seal','detect'):observe.replay(a.name,cfg)
    if a.start!='tables':
        import subprocess
        import sys
        from trial import HERE
        subprocess.run([sys.executable,'-B',str(HERE/'optical.py'),a.name,'--write'],check=True)
    observations(a.name,cfg)
