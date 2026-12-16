"""Offline transport, archive and link checks that accompany the city ledger."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import posixpath
import re
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[3]


def require(value,message):
    if not value:raise ValueError(message)


def links(body):
    for value in re.findall(r'\]\(([^)]+)\)',body):
        path=value.split('#',1)[0]
        if path and '://' not in path:yield path


def local_links(root):
    checked=0
    for name,heading in [('STATUS.md','## 城市级'),('docs/session-log.md','## 2026-12-16｜5.1'),
                         ('docs/Tidal-plan.md','## 5 城市级'),('docs/day2-geometry.md',None)]:
        path=root/name
        body=path.read_text(encoding='utf8')
        if heading:
            require(heading in body,'Missing section '+heading)
            body=body.split(heading,1)[1].split('\n## ',1)[0]
        for rel in links(body):
            require((path.parent/rel).exists(),f'Missing {name} link {rel}')
            checked+=1
    return checked


def check_archive(file,root):
    with ZipFile(file) as z:
        names=set(z.namelist())
        require(len(names)==len(z.infolist()),'Duplicate archive entry')
        dirs={p.as_posix() for f in names for p in Path(f).parents}
        hashes=json.loads(z.read('SHA256.json'))
        require(set(hashes)==names-{'SHA256.json'},'Incomplete archive index')
        n=media=0
        for key,value in hashes.items():
            require(posixpath.normpath(key)==key and '\\' not in key and ':' not in key and
                    not key.startswith(('/','../')),'Unexpected archive path')
            data=z.read(key)
            require(sha256(data).hexdigest()==value,'Corrupt archive item '+key)
            if key.startswith('output/'):
                require(data==(root/key).read_bytes(),'Changed published file '+key)
                media+=1
            if key.endswith('.md'):
                for rel in links(data.decode('utf8')):
                    target=posixpath.normpath(posixpath.join(posixpath.dirname(key),rel))
                    require(target in names or target in dirs,f'Missing {key} link {rel}')
                    n+=1
        require(n and media>=12,'Incomplete media or links')
        return dict(files=len(hashes),outputs=media,links=n)


def player(file):
    with ZipFile(file) as z:
        names=z.namelist()
        require(len(names)==len(set(names)) and z.testzip() is None,'Corrupt replay archive')
        require({'Play.cmd','Check.cmd','Baseline.cmd','TidalCity.dll','Player.ps1'}<=set(names),'Replay controls')
        m=json.loads(z.read('manifest.json'))
        require(set(m['profiles'])=={'AA','AB'},'Missing replay option')
        for key,items in m['profiles'].items():
            for name,digest in items.items():
                require(sha256(z.read(key+'/'+name)).hexdigest()==digest,'Replay input '+name)
        require(sha256(z.read('TidalCity.dll')).hexdigest()==m['player'],'Replay DLL')
        require(z.read('Tidal-City-Street.mp4')==(file.parent/'Tidal-City-Street.mp4').read_bytes(),'Replay film')
        return len(names)


def incident_frames(destination,root=ROOT):
    """Index measured contacts and actual video frames. Retain unsampled events."""
    evidence=root/'regional/city/evidence'
    samples=[]
    for run,clip,name,key,src in [('railF3','inspection','Inspection','index','source_frame'),
                                  ('railF4','refusal','Refusal','frames','source')]:
        base=evidence/'film'/run
        meta=json.loads((base/(clip+'.json')).read_bytes())
        index=base/(clip+'_frames.csv')
        movie=root/'output'/('Tidal-City-'+name+'.mp4')
        require(sha256(index.read_bytes()).hexdigest()==meta[key],'Frame index '+clip)
        require(sha256(movie.read_bytes()).hexdigest()==meta.get('video_sha256',meta.get('sha256')),'Film '+clip)
        fps=meta.get('fps') or json.loads((base/'cancelled.json').read_bytes())['fps']
        with index.open(encoding='utf-8-sig') as f:frames=list(csv.DictReader(f))
        require(len(frames)==meta['decoded'] and all(i==int(r['frame']) for i,r in enumerate(frames)),'Film clock')
        with (evidence/'street'/run/'rail_contacts.csv').open(encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                lo,hi=int(r['begin']),int(r['end'])
                hits=[x for x in frames if lo<=float(x['tick'])<hi+1]
                nearest=min(hits,key=lambda x:abs(float(x['tick'])-int(r['worst_tick'])),default=None)
                samples.append(dict(run=run,model=r['model'],begin=lo,end=hi,contact_ticks=r['samples'],
                    min_gap_m=r['min_gap_m'],worst_tick=r['worst_tick'],video=movie.relative_to(root).as_posix(),
                    matched_frames=len(hits),frames=' '.join(x['frame'] for x in hits),
                    nearest_source=nearest[src] if nearest else '',frame_tick=nearest['tick'] if nearest else '',
                    seconds=round(int(nearest['frame'])/fps,3) if nearest else ''))
    with (destination/'contact_frames.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,list(samples[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(samples)
    return dict(episodes=len(samples),matched_frames=sum(x['matched_frames'] for x in samples),
                unobserved=sum(x['matched_frames']==0 for x in samples))


def review(root=ROOT):
    out=root/'output'
    street=root/'regional/city/evidence/street'
    def records(name):
        with (street/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
    trials=records('attempts.csv')
    pairs=records('study.csv')
    return dict(local_links=local_links(root),archive=check_archive(out/'Tidal-City-Day1.zip',root),
                player_files=player(out/'Tidal-City-Player.zip'),attempts=len(trials),
                completed=sum(x['completed']=='1' for x in trials),
                paired=len(pairs),passed=sum(x['result']=='passed' for x in pairs),
                pair_results=[dict(trial=x['trial'],control=x['control'],result=x['result'],
                              city_pp=float(x['city_pp']),corridor_pp=float(x['corridor_pp'])) for x in pairs])


if __name__=='__main__':print(json.dumps(review(),indent=2))
