"""Bundle the offline viewers after local game, media and browser checks.

Only portable content is copied. A separate browser pass reads the extracted
files before publication. Use --finish to publish that exact archive.
"""
from __future__ import annotations
import argparse
import json
import hashlib
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from replicate import ROOT,DATA,HERE,read,ensure,fingerprint

B=ROOT/'build/regional/bridge/media'
V=ROOT/'build/regional/vision/held-view'
OUTPUT=ROOT/'output'
NAME='Tidal-Watch.zip'
DEST=OUTPUT/NAME
PAGES=('Tidal-Vision','Tidal-Comparison','Tidal-Mounts','Tidal-Camera-Lab')
MOVIES=('Tidal-Vision','Tidal-Highlights','Tidal-Mounts','Tidal-Camera-Lab')
REPORTS=('pdf/Tidal-Vision-Results.pdf','pdf/Tidal-Regional-Results.pdf')
ITEMS=tuple(p+'.html' for p in PAGES)+tuple(p+'.mp4' for p in MOVIES)+REPORTS
START='START-HERE.txt'
RECEIPT='CONTENTS.sha256'


class Offline(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=set()
    def handle_starttag(self,tag,attrs):
        for k,z in attrs:
            if k in ('src','href','poster'):
                ensure(z and ':' not in z and not z.startswith('/') and '..' not in z,'external reference')
                leaf=z.split('#')[0]
                if leaf:self.links.add(leaf)


def inspect(folder):
    listing={name:fingerprint(folder/name) for name in ITEMS}
    for n in PAGES:
        doc=(folder/(n+'.html')).read_text(encoding='utf8')
        refs=Offline();refs.feed(doc);refs.close()
        ensure(refs.links<=set(listing),'missing reference '+n)
        ensure({name+'.html' for name in PAGES if name!=n}<=refs.links,'disconnected viewer '+n)
        if n in MOVIES:ensure(n+'.mp4' in refs.links,'unpaired video')
    for f in REPORTS:
        with (folder/f).open('rb') as stream:ensure(stream.read(5)==b'%PDF-','missing brief')
    return listing


def checked():
    item=inspect(OUTPUT)
    gallery=read(V/'gallery.json')
    gallery_check=read(V/'checks.json')
    mounts=read(B/'checked.json')
    preview=read(DATA/'highlights/reel.json')
    film=read(HERE/'evidence/acceptance.json')['film']
    comparison=read(DATA/'comparison/checked.json')
    paired=read(DATA/'comparison/page.json')
    measures=read(HERE/'evidence/results.json')
    masked=read(HERE/'evidence/subsets.json')
    references={'Tidal-Mounts.html':mounts['html'],'Tidal-Mounts.mp4':mounts['video'],
       'Tidal-Highlights.mp4':preview['movie'],'Tidal-Camera-Lab.mp4':read(V/'video.json')['encoded'],
       'Tidal-Camera-Lab.html':gallery['html'],'Tidal-Vision.html':film['player'],'Tidal-Vision.mp4':film['sha256'],
       'Tidal-Comparison.html':comparison['page']}
    ensure(all(item[k]==v for k,v in references.items()),'untested media')
    ensure(gallery['media']==fingerprint(V/'video.json') and
           gallery['events']==gallery_check['events'] and gallery['frames']==gallery_check['frames']==8960,'gallery')
    ensure(paired['results']==fingerprint(HERE/'evidence/results.json')
           and paired['page']==comparison['page'] and paired['rounds']==comparison['count']==75
           and paired['trips']==comparison['trips']==27400 and comparison['ticks']==masked['trials'],'traffic charts')
    inventory=read(HERE/'inventory/check.json')
    ensure(comparison['timed']==50 and comparison['direct']==4,'matched openings')
    post=read(HERE/'shadow/alternatives.json')['prior_test']
    ensure(gallery['votes']['post']==post and gallery_check['decisions']['all']==post['polls']
           and gallery_check['decisions']['changed']==post['changes'],'city vote viewer')
    ensure(paired['stock']==fingerprint(HERE/'inventory/check.json') and
            comparison['stockPolls']==inventory['polls']==1230 and
            comparison['stockSamples']==sum(v['all']['samples'] for v in inventory['methods'].values()),'stock display')
    road=read(HERE/'evidence/road.json')['totals']
    ensure(road==paired['road'] and all(road[k]==comparison[v] for k,v in (
        ('poses','rawTicks'),('cars','paths'),('steps','stepCount'),('scans','scans'),('states','knots'))),
        'recorded trajectory playback')
    curb=[read(ROOT/'regional/curb/evidence'/(q+'.json')) for q in ('confirm','curb')]
    ensure(mounts['curb']['images']==sum(a['polls'] for r in curb for a in r['summary'].values()) and
           mounts['curb']['activeViews']==sum(a['active'] for r in curb for a in r['summary'].values()),'street pages')
    ensure(mounts['frames']==1536 and not mounts['sync'] and not preview['rehearsal'],'rehearsal')
    ensure(all(r['offline'] and not r['errors'] for r in (mounts,gallery_check,comparison)),'browser validation')
    ensure(preview['source']==film['sha256'],'preview source')
    study=measures['methods']['Peaks']['methods']['centre']
    n=study['pairs']
    intro=f"""TIDAL SIGHT    /    游戏实录与试验数据

先解压。双击 Tidal-Vision.html，用 Edge 或 Chrome 打开。无需联网或安装游戏。

快速看完    Tidal-Highlights.mp4    {preview['frames']/30:.1f} 秒
连续实录    Tidal-Vision.html         两次完整演示，约 {film['seconds']:.0f} 秒
逐轮对比    Tidal-Comparison.html     75 轮，27,400 趟，同一车流比较 5 种配置
相机检验    Tidal-Camera-Lab.html    两座留出城市，含遮挡和漏计
高低镜位    Tidal-Mounts.html        三处道路对照，含单线提醒。点“路边停车”查看两座新城市的 {mounts['curb']['images']} 次判断。

逐轮数据页下方可展开开通时间、区间车数、镜位和固定车道波动四项复核。
相机回放页展开换向建议，可跳到判断相反的图像，核对低速车辆方向和补测结果。
英文简报    pdf/Tidal-Vision-Results.pdf
非视觉基线  pdf/Tidal-Regional-Results.pdf

两条试验路同时接收相同请求。上方一直保持 2+2，下方用中央镜头判断。
红叉表示停止放行。清空由独立车辆和路径检查确认。复核后看绿箭头和实车方向。
点逐轮对比中的“看借道”和“看归还”可查看该轮车辆与护栏，点车身可核对单趟耗时。\n展开“只看入口或两端”，可切换同组记录，查看计数漂移和区间内实测车辆数。
主试验中，单颗中央相机在 {n} 轮早晚峰节时 {study['saving']:.2%}，包含入口等待。
短片和连续实录来自单独的游戏演示，实际数字可能不同。片中的 2+2 对照没有启用潮汐车道。
城市相机片段来自自然车流，未在那里改造车道。所有结果只描述相应的模拟条件。

Open Tidal-Vision.html after extracting the entire folder.
The viewer runs offline with its video alongside it. Both driving films have optional English captions.
Start with pdf/Tidal-Vision-Results.pdf for the camera test.
The two demonstration rounds are separate from the main paired trial.
The city recordings check camera visibility. No borrowed lane was opened on a city street.
This is the viewing package. The game mod and data bundle are distributed separately.
"""
    return item,('\ufeff'+intro.replace('\n','\r\n')).encode('utf8')


def receipt(files):
    return ''.join(h+'  '+k+'\n' for k,h in sorted(files.items())).encode('utf8')


def package(staging,finish):
    ensure(not DEST.exists(),'watch archive exists')
    root=DATA/staging
    zip_path=root/NAME
    extracted=root/'离线演示 Tidal'
    files,doc=checked()
    files[START]=hashlib.sha256(doc).hexdigest()
    stamp=receipt(files)
    if finish:
        report=read(root/'navigation.json')
        ensure(report['offline'] and not report['errors'] and report['sites']==3 and report['pages']==4 and
               report['preview'] and report['sequences']==3,'navigation')
        ensure(report['manifest']==hashlib.sha256(stamp).hexdigest(),'viewer checks out of date')
        ensure(read(root/'sealed.json')['sha256']==fingerprint(zip_path),'archive changed')
    else:
        root.mkdir(parents=True,exist_ok=False)
        with zipfile.ZipFile(zip_path,'x',allowZip64=True) as z:
            def new(name):
                info=zipfile.ZipInfo(name,(2026,12,15,0,0,0))
                info.compress_type=zipfile.ZIP_DEFLATED if name.endswith(('.html','.txt','.sha256')) else zipfile.ZIP_STORED
                info.create_system=3;info.external_attr=0o100644<<16
                return info
            z.writestr(new(START),doc)
            for name in ITEMS:
                with (OUTPUT/name).open('rb') as a,z.open(new(name),'w') as b:shutil.copyfileobj(a,b,2**20)
            z.writestr(new(RECEIPT),stamp)
        with zipfile.ZipFile(zip_path) as z:
            ensure(sorted(z.namelist())==sorted([*files,RECEIPT]),'package files')
            z.extractall(extracted)
        seal=dict(sha256=fingerprint(zip_path),bytes=zip_path.stat().st_size,sources=files,
                  manifest=hashlib.sha256(stamp).hexdigest())
        (root/'sealed.json').write_text(json.dumps(seal,indent=2,sort_keys=True)+'\n',encoding='utf8',newline='\n')
    ensure((extracted/RECEIPT).read_bytes()==stamp and (extracted/START).read_bytes()==doc,'instructions or inventory')
    ensure(all(files[n]==v for n,v in inspect(extracted).items()),'changed viewer')
    if finish:
        with zip_path.open('rb') as f,DEST.open('xb') as d:shutil.copyfileobj(f,d,2**20)
        ensure(fingerprint(DEST)==read(root/'sealed.json')['sha256'],'failed copy')
        print(DEST,DEST.stat().st_size,fingerprint(DEST))
    else:print('Checked extraction',len(files)+1,zip_path.stat().st_size,extracted)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--staging',default='viewer-kit')
    p.add_argument('--finish',action='store_true')
    a=p.parse_args()
    ensure(bool(re.fullmatch('[A-Za-z0-9_-]+',a.staging)),'invalid staging')
    package(a.staging,a.finish)
