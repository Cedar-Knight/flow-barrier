"""Build a local read-only mod with the verified A/B and A/A inputs.

Run the normal -Check path and inspect the compiled public DLL before packing.
Exercise only the non-launching path of the extracted copy. The real host
opens a game window only through the user's Play or Baseline command.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
import json
import subprocess
import os
from check_stage import exercise

HERE=Path(__file__).resolve().parent
CITY=HERE.parent
ROOT=CITY.parents[1]
OUT=ROOT/'output'
BUILD=ROOT/'build/regional/city'
E=CITY/'evidence'
VIEW=E/'view'
GAME=Path('D:/steam/steamapps/common/Cities_Skylines')
WORKSHOP=Path('D:/steam/steamapps/workshop/content/255710/1637663252')
FF=ROOT/'build/demo/encoder/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe'
APP=BUILD/'check-View/TidalCity.dll'
ZIP='Tidal-City-Player.zip'

def need(ok,msg):
    if not ok:raise ValueError(msg)

def hash_bytes(data):return sha256(data).hexdigest()
def digest(path):return hash_bytes(path.read_bytes())
def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))

def ps(target,*args,fail=None):
    command=['powershell.exe','-NoProfile','-NoLogo','-NonInteractive','-File',str(target),*args]
    need('-Open' not in command,'Cannot open an interactive session while building')
    env=dict(os.environ)
    env['PSMODULEPATH']=str(Path(env['SYSTEMROOT'])/'System32/WindowsPowerShell/v1.0/Modules')
    done=subprocess.run(command,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=120,env=env)
    text=(done.stdout+done.stderr).decode('utf-8','replace')
    if fail:
        need(done.returncode!=0 and fail in text,'Wrong rejection\n'+text[-520:])
    else:need(done.returncode==0,'PowerShell failed\n'+text[-1100:])
    return done.stdout.decode('utf-8','replace')

def assemble():
    ps(CITY/'Play.ps1','-Check')
    ps(CITY/'Play.ps1','-Baseline','-Check')
    ps(CITY/'checks/AudioScope.ps1')
    lab,manual=read(E/'quiet/audio-scope.json')
    need(lab['variant']=='Rehearsal' and len(lab['setters'])==4 and
         manual['variant']=='Watch' and manual['methods']>100 and not manual['setters'],'Watch compilation')
    return APP.read_bytes()

def inputs(choice,baseline):
    key=choice['trial']+'-'+choice['control']
    source=VIEW if baseline else VIEW/key
    fixture=BUILD/'runs'/choice['overview']
    diagram=read(source/'maps.json')
    group=['quietB','quietC'] if baseline else [choice['control'],choice['trial']]
    need(diagram['names']==group,'Viewer sources')
    data={p:(source/p).read_bytes() for p in ('roads.csv','timeline.csv','overlay.bin')}
    if not baseline:
        data['trial.txt']=(source/'trial.txt').read_bytes()
    for file in data:
        need(hash_bytes(data[file])==diagram['files'][file],'Changed '+file)
    data['maps.json']=(source/'maps.json').read_bytes()
    if not baseline:
        need(choice['breakdown'] and choice['overview_sha256']==digest(source/'overview.json')
             and choice['directions_sha256']==digest(source/'directions.csv'),'Missing overview')
        overview=read(source/'overview.json')
        need(overview['names']==group,'Summary source')
        for file in ('total.csv','link_counts.csv','maps.json'):
            need(digest(source/file)==overview['files'][file],'Wrong '+file)
        for file in ('total.csv','link_counts.csv','overview.json','directions.csv'):
            data[file]=(source/file).read_bytes()
        data['breakdown.txt']=(fixture/'breakdown.txt').read_bytes()
        if 'intervention' in choice:
            data['intervention.txt']=(fixture/'intervention.txt').read_bytes()
            need([int(x) for x in data['intervention.txt'].decode('ascii').split()]==choice['intervention'] and
                 choice['action_source']==digest(CITY/'evidence/street'/group[1]/'actions.csv'),'Intervention clock')
        for file,value in data.items():
            need(value==(fixture/file).read_bytes(),'Differs from staged comparison '+file)
    for file,lines in {'survey.txt':['Fix the Traffic','512'],'lab.txt':['View','3','Graphics'],
                       'focus.txt':['35778 5620 35006 2739','17368 9519 7715 10595 24701','328.0']}.items():
        data[file]=(fixture/file).read_bytes()
        need(data[file].decode('ascii').splitlines()==lines,'Staging '+file)
    data['capture.txt']=b'Watch\r\n'
    return data

def scene_assets(choice):
    if not choice.get('scene'):return {},None
    name=choice['scene']
    proof=read(E/'film'/name/'highlight.json')
    movie=OUT/'Tidal-City-Street.mp4'
    aligned=read(VIEW/choice['overview']/'view.json')['scene']
    need(aligned['run']==name and aligned['return_to_road'] and
         proof['video_sha256']==choice['scene_sha256']==digest(movie),'Unverified video')
    rows=(BUILD/'runs'/choice['overview']/'scene.txt').read_text(encoding='utf-8-sig').splitlines()
    need(len(rows)==7 and Path(rows[0]).resolve()==FF.resolve() and Path(rows[1]).resolve()==movie.resolve() and
         rows[2]==name and int(rows[3])==proof['fps'] and int(rows[4])==proof['decoded'] and
         rows[5] in ('along','opposite') and [int(k) for k in rows[6].split(',')]==aligned['chapters'],'Scene staging')
    return {movie.name:movie.read_bytes()},dict(name=name,digest=digest(movie),decoder=str(FF),
        decoder_hash=digest(FF),rate=proof['fps'],frames=proof['decoded'],orientation=rows[5],chapters=rows[6])

def dependencies():
    files=['Cities.exe','Files/Scenarios/Fix the Traffic.crp']
    files+=['Cities_Data/Managed/'+dll+'.dll' for dll in ('UnityEngine','ICities','Assembly-CSharp','ColossalManaged')]
    return {name:digest(GAME/name) for name in files}|{'TMPE.API.dll':digest(WORKSHOP/'TMPE.API.dll')}

def script(idx):
    # Reuse the reviewed foreground launch, save guard and exact-file cleanup
    # from the project. Fail to assemble if that contract changes.
    original=(CITY/'Run.ps1').read_text(encoding='utf8')
    def piece(first,last,offset=0):
        p=original.index(first,offset)
        return original[p:original.index(last,p) if last else None].rstrip()
    source=(HERE/'Player.ps1.in').read_text(encoding='utf8')
    install=piece('$hash=(Get-FileHash -LiteralPath $dll)',"    if($Mode -eq 'Camera'){")
    start=piece("    $env:SteamAppId=$env:SteamGameId='255710'",'    Write-Output "City Lab')
    window=piece('        $session=Start-Process','    }else{')
    for field,value in {
        'MANIFEST':hash_bytes(idx),
        'GUARD':piece('$parent=Join-Path $env:LOCALAPPDATA','New-Item -ItemType Directory -Path $bin -Force'),
        'SAVES':piece('function Get-CitySaveState','New-Item -ItemType Directory -Path $folder'),
        'INSTALL':install,
        'FOREGROUND':start+'\n'+window,
        'CLEANUP':piece('    if((@(Get-CitySaveState) -join',None)
    }.items():
        marker='__'+field+'__'
        need(source.count(marker)==1,'Bad template')
        source=source.replace(marker,value)
    need(source.count('Start-Process')==1 and source.count('-WindowStyle Normal')==1 and
         all(q not in source for q in ('$launcher','$python','-Recurse','AudioListener','-WindowStyle Hidden','__')),
         'Unexpected launch code')
    return source.replace('\n','\r\n').encode('ascii')

def launcher(args):
    psline='powershell.exe -NoLogo -NoProfile -NonInteractive -File "%~dp0Player.ps1" '
    lines=['@echo off','setlocal',r'set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"']
    for a in args:
        lines.extend((psline+a,'if errorlevel 1 goto :failure'))
    if args[0]=='-Check':lines.append('pause')
    lines.extend(['exit /b 0',':failure','echo Unable to proceed. Review the message above.','pause','exit /b 1'])
    return ('\r\n'.join(lines)+'\r\n').encode('ascii')

def package():
    compiled=assemble()
    choice=read(VIEW/'current.json')
    payload,scene=scene_assets(choice)
    manifest=dict(player=hash_bytes(compiled),host=dependencies(),profiles={},scene=scene)
    payload['TidalCity.dll']=compiled
    for tag in ('AA','AB'):
        items=inputs(choice,tag=='AA')
        manifest['profiles'][tag]={file:hash_bytes(data) for file,data in items.items()}
        for file,data in items.items():payload[tag+'/'+file]=data
    idx=(json.dumps(manifest,indent=2,sort_keys=True)+'\n').encode()
    text='独立的移栏录制没有通过全部验收，没有作为成功演示装入回放。'
    if scene:
        marks='  /  '.join(f'{v} {int(t)/scene["rate"]:.2f} 秒' for v,t in
                          zip(['护栏横移','车辆驶入','护栏归位'],scene['chapters'].split(',')))
        note='临时限制了沿街出入。已做路灯平面避让，中央带未改造。' if scene['name']=='railF4' else '原位与 6 根路灯重合。中央带比内侧车道高 30 厘米，未验证车轮爬升。'
        text=('点 **观看移栏实录** 看同路另一次试验。底部可以直接跳转，也可以暂停、继续、重播。'
              '返回交通视图后地图保持原来的时刻。需要本机已验证的视频解码器。\n\n'+marks+'。'+note)
    guide=(HERE/'README.md').read_text(encoding='utf8').replace('回放包有通过验收的独立移栏片段时，会提供“观看移栏实录”按钮。该片段与全城统计来自两次不同的试验。',text)
    payload.update({'manifest.json':idx,'Player.ps1':script(idx),'README.txt':guide.replace('**','').encode('utf-8-sig'),
                    'Play.cmd':launcher(['-Open']),'Baseline.cmd':launcher(['-Open -Baseline']),
                    'Check.cmd':launcher(['-Check','-Check -Baseline'])})
    with TemporaryDirectory(prefix='.tidal-player-',dir=OUT) as tmp:
        temp=Path(tmp)
        stage=temp/'全城 对照'
        file=temp/ZIP
        with ZipFile(file,'x') as bundle:
            for key,data in sorted(payload.items()):
                need(data and not key.startswith('/') and '..' not in key and '\\' not in key,'Bad file name')
                bundle.writestr(key,data,compress_type=ZIP_STORED if key.endswith('.mp4') else ZIP_DEFLATED)
        with ZipFile(file) as test:
            need(len(test.namelist())==len(payload) and test.testzip() is None,'CRC check')
            test.extractall(stage)
        need(all((stage/key).read_bytes()==data for key,data in payload.items()),'Round trip')
        exercise(stage,ps,need,manifest['profiles'],scene)
        main=stage/'Player.ps1'
        settings=ps(main,'-Check')
        baseline=ps(main,'-Check','-Baseline')
        need('Checked AB' in settings and 'Checked AA' in baseline and
             ('Film enabled='+str(bool(scene))) in settings and 'Film enabled=False' in baseline,'Dry run')
        print(settings.strip(),baseline.strip())
        # Corrupt only this disposable extracted copy. Never execute Play.cmd.
        ps(main,fail='Choose -Check or -Open.')
        for name in ('AB/timeline.csv','TidalCity.dll','manifest.json'):
            item=stage/name
            item.write_bytes(item.read_bytes()+b'x')
            ps(main,'-Check',fail='File missing or changed.')
            item.write_bytes(payload[name])
        print('Four refusals verified. No game launched.')
        print(len(payload),'files',file.stat().st_size,'bytes',digest(file))
        file.replace(OUT/ZIP)

if __name__=='__main__':package()
