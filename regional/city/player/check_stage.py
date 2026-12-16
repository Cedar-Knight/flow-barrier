"""Scratch-only release tests. Replace the process boundary completely."""
from pathlib import Path

def exercise(stage,ps,need,profiles,scene):
    workspace=stage.resolve()
    profile=workspace/'mock-profile'
    mod=profile/'Colossal Order/Cities_Skylines/Addons/Mods/TidalCity'
    mod.parent.mkdir(parents=True)
    control=stage/'mock.ps1'
    prototype=(stage/'Player.ps1').read_text('ascii')
    start=prototype.index('        $session=Start-Process')
    stop=prototype.index('        $status=$session.ExitCode',start)+len('        $status=$session.ExitCode')
    assertion=r"""
    if($env:TIDAL_CITY -cne $folder -or $env:SteamAppId -ne '255710' -or $env:SteamGameId -ne '255710'){
        throw 'Incorrect session scope'
    }
    if((Get-FileHash -LiteralPath $copy).Hash -ne $info.player){throw 'Wrong temporary DLL'}
    if(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'extra.test')){
        Set-Content -LiteralPath (Join-Path $mod 'opaque.dat') -Value 'preserve'
    }
    if(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'abort.test')){throw 'Simulated launch failure'}
    Set-Content -LiteralPath "$folder\survey.log" -Encoding ASCII -Value @(
        "MOCK COMPLETE tick=$Frames (for staging only)",'MOCK Exit dedicated survey')
    $status=0"""
    script=prototype[:start]+assertion+prototype[stop:]
    script=script.replace("Get-Process -Name Cities -ErrorAction SilentlyContinue",
                          "Test-Path -LiteralPath (Join-Path $PSScriptRoot 'busy.test')")
    script=script.replace("Get-Process -Name steam -ErrorAction SilentlyContinue",
                          "Test-Path -LiteralPath (Join-Path $PSScriptRoot 'steam.test')")
    script=script.replace('$env:LOCALAPPDATA',"(Join-Path $PSScriptRoot 'mock-profile')")
    script=script.replace('([System.IO.Path]::GetTempPath())','$PSScriptRoot')
    script=script.replace('$Open','$Fixture').replace('-Open','-Fixture')
    need(all(key.lower() not in script.lower() for key in (
        'Start-Process','get-process','System.Diagnostics','-Open','$open','LOCALAPPDATA','GetTempPath',
        '-Recurse','-Command','Invoke-Expression','Invoke-Item','Invoke-Command','WaitForExit','CreateProcess'
    )) and 'mock-profile' in script and '$Fixture' in script,'Test boundary')
    control.write_text(script,encoding='ascii')
    # Require steering only inside the disposable extracted fixture.
    need(workspace==stage.resolve() and workspace.parent.name.startswith('.tidal-player-')
         and not stage.is_symlink() and mod.resolve().is_relative_to(workspace),'Unexpected test root')
    ps(control,'-Fixture',fail='Steam client must already')
    (stage/'steam.test').touch()
    (stage/'busy.test').touch()
    ps(control,'-Fixture',fail='Another Cities session')
    (stage/'busy.test').unlink()
    need(not list(workspace.glob('Tidal-Player-*')) and not mod.exists(),'Unexpected installation')
    for tag,args in [('AB',[]),('AA',['-Baseline'])]:
        prior=set(workspace.glob('Tidal-Player-*'))
        ps(control,'-Fixture',*args)
        fresh,=set(workspace.glob('Tidal-Player-*'))-prior
        expected=set(profiles[tag])|{'survey.log','save-check.txt'}
        if tag=='AB' and scene:
            expected.add('scene.txt')
            setup=(fresh/'scene.txt').read_text(encoding='utf-8-sig').splitlines()
            need(len(setup)==7 and Path(setup[1])==workspace/'Tidal-City-Street.mp4' and
                 setup[2:]==[scene['name'],str(scene['rate']),str(scene['frames']),scene['orientation'],scene['chapters']],'Scene file')
        need({f.name for f in fresh.iterdir()}==expected and
             all((fresh/key).read_bytes()==(stage/tag/key).read_bytes() for key in profiles[tag]) and
             not mod.exists(),'Staged data or temporary mod cleanup')
    (stage/'abort.test').touch()
    ps(control,'-Fixture',fail='Simulated launch failure')
    need(not mod.exists(),'Did not clean up after simulated launch failure')
    (stage/'abort.test').unlink()
    (stage/'extra.test').touch()
    ps(control,'-Fixture')
    need((mod/'opaque.dat').is_file() and (mod/'TidalCity.dll').read_bytes()==(stage/'TidalCity.dll').read_bytes(),
         'The modified directory must be left untouched')
    ps(control,'-Fixture',fail='Review existing TidalCity folder')
    print('Scratch staging verified for AA, AB, missing Steam, busy session, abort, modified folder and existing mod.')
