"""Replay the published presentation clock from frame and movement ledgers."""
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

KEYS='frame time read_at pose newest clock stroke reference completed'.split()
def require(cond,why):
    if not cond:raise ValueError(why)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    return json.loads(path.read_text(encoding='utf8'))

def series(steps,span):
    # The archive stores only advancing ticks and exceptions. Time is
    # discrete in the simulation, continuous in the rendering thread.
    prior=0
    data=[0]
    for step in steps:
        tick=int(step['tick'])
        before=int(step['before']);after=int(step['after'])
        require(prior<tick<=span and before==data[-1] and abs(after-before)<=1 and
                0<=after<=416,'Non-contiguous movement record')
        data.extend([before]*(tick-prior-1))
        data.append(after)
        prior=tick
    data.extend([data[-1]]*(span-prior))
    return data

def compare(frames,positions):
    latest=-1
    prev=-1.
    sent=-1
    n=motion=bad=stale=lagged=old=trimmed=0
    peak=clip=pub=0.
    first=None
    last=None
    contemporary=None
    for i,line in enumerate(frames):
        n+=1
        t=float(line['time']);qty=float(line['pose'])
        mark=int(line['newest'])
        require(int(line['frame'])==i and prev<t<=len(positions)-1 and
                latest<=mark<len(positions) and mark>=0 and mark<=int(line['clock']) and 0<=qty<=416,
                'Invalid film timestamp')
        if first is None:first=t
        last=t
        prev=t;latest=mark
        revised=line.get('reference','')!=''
        if contemporary is None:contemporary=revised
        require(contemporary==revised and revised==(line.get('completed','')!=''),'Inconsistent clock edition')
        if revised:
            ref=float(line['reference']);done=int(line['completed'])
            require(math.isfinite(ref) and 0<=ref<=len(positions)-1 and sent<=done<=mark and
                    abs(t-min(ref,done))<.000001,'Incorrect presentation clock')
            sent=done
            if t<ref:
                trimmed+=1
                clip=max(clip,ref-t)
        def interp(x):
            lo=int(x)
            return positions[lo]+(x-lo)*(positions[min(lo+1,len(positions)-1)]-positions[lo])
        err=abs(interp(t)-qty)
        diagnostic=abs(interp(min(t,mark))-qty)
        # Only the displayed time qualifies. The second calculation can
        # explain a mismatch, but it cannot rescue a rejected recording.
        peak=max(peak,err)
        pub=max(pub,diagnostic)
        if line['stroke']=='MOVE':motion+=1
        if t>mark:lagged+=1
        if err>=.001:bad+=1
        if diagnostic>=.001:old+=1
        if int(line['read_at'])!=int(t)//32*32:stale+=1
    require(n>0,'Empty film ledger')
    return dict(frames=n,first=round(first,4),last=round(last,4),motion=motion,
        source='published' if contemporary else 'reference',limited_frames=trimmed,max_limit_ticks=round(clip,6),
        display_ahead=lagged,display_mismatch=bad,peak_error_steps=round(peak,6),stale_counts=stale,
        latest_mismatch=old,latest_error_steps=round(pub,6),
        passed=bad==0 and stale==0 and old==0 and lagged==0)

def write(folder,out,frames):
    out.mkdir(parents=True,exist_ok=True)
    span=int((folder/'survey.txt').read_text().splitlines()[1])
    with (folder/'rail.csv').open() as f:
        raw=series(csv.DictReader(f),span)
    proof=compare(frames,raw)
    stream=io.StringIO(newline='')
    exporter=csv.DictWriter(stream,fieldnames=KEYS,lineterminator='\n',extrasaction='ignore')
    exporter.writeheader()
    exporter.writerows(frames)
    dest=out/'clock.csv.gz'
    dest.write_bytes(gzip.compress(stream.getvalue().encode('ascii'),mtime=0))
    proof.update(run=folder.name,limit=span,ledger=sha(dest),rail=sha(folder/'rail.csv'),
                 frames_source=sha(folder/'live.csv'))
    (out/'clock.json').write_text(json.dumps(proof,sort_keys=True,indent=2)+'\n',encoding='utf8',newline='\n')
    return proof

def validate(root):
    for file in sorted((root/'film').glob('*/clock.json')):
        summary=read(file)
        p=file.parent
        name=p.name
        ledger=p/'clock.csv.gz'
        require(summary['ledger']==sha(ledger) and summary['run']==name,'Changed film clock')
        street=root/'street'/name
        if (street/'cancelled_rail.json').is_file():
            cancelled=read(street/'cancelled_rail.json')
            require(cancelled['movement_ticks']==0 and cancelled['checked_ticks']==summary['limit'] and
                    cancelled['raw_ledger']==summary['rail'] and not (street/'motion.csv').exists() and
                    not (p/'film.json').exists() and not (p/'highlight.json').exists(),'Invalid cancellation')
            positions=series([],summary['limit'])
        else:
            with (street/'motion.csv').open() as f:
                positions=series(csv.DictReader(f),summary['limit'])
        with gzip.open(ledger,'rt') as f:
            result=compare(csv.DictReader(f),positions)
        require(all(summary[k]==v for k,v in result.items()),'Mismatched clock audit')
        if (p/'cancelled.json').exists():
            info=read(p/'cancelled.json')
            require((street/'cancelled_rail.json').exists() and result['motion']==0 and
                    result['passed'] and not info['admitted'] and info['clock']==sha(file)
                    and info['frames']==result['frames'] and info['name']==name and
                    info['frame_ledger']==summary['frames_source'],'Invalid cancelled clip')
        proof=street/'verification.json'
        if proof.exists():
            require(read(proof)['rail']['files']['rail.csv']==summary['rail'],'Unmatched mechanism')
        film=p/'film.json'
        if film.exists():
            data=read(film)
            require(result['passed'] and data['frame_ledger']==summary['frames_source'] and
                    data['frames']==result['frames'] and data['rail']['clock']==sha(file),'Unmatched footage')
        require(result['passed'] or not (p/'highlight.json').exists(),'Reject mistimed highlight')
        print(f"Film clock      {name}   {result['frames']} frames   {result['display_mismatch']} misaligned"
              f"   {result['stale_counts']} stale count displays   pass={result['passed']}")
