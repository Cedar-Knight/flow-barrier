[CmdletBinding()]
param(
    [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
    [string]$RunRoot,
    [switch]$AutoPlay,
    [switch]$Truck,
    [switch]$EntryRule,
    [switch]$Legacy,
    [ValidateSet('Morning','Evening','Balanced')][string]$Scene='Morning',
    [switch]$Background,
    [ValidateRange(1024,4096)][int]$Width=1600,
    [ValidateRange(600,2400)][int]$Height=900
)
$ErrorActionPreference='Stop'
if(Get-Process -Name Cities -ErrorAction SilentlyContinue) {
    throw 'Please save your work and exit Cities: Skylines before starting Tidal.'
}
$steam=(Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
if(!$steam){$steam='D:\steam'}
if(!(Test-Path -LiteralPath (Join-Path $Game 'Cities.exe')) -and !$PSBoundParameters.ContainsKey('Game')){
    $Game=Join-Path $steam 'steamapps\common\Cities_Skylines'
}
$exe=Join-Path $Game 'Cities.exe'
if(!(Test-Path -LiteralPath $exe -PathType Leaf) -or
   !(Test-Path -LiteralPath (Join-Path $Game 'Cities_Data\Managed\ICities.dll') -PathType Leaf)){
    throw 'Cities: Skylines 1 not found. Specify -Game with the Cities_Skylines folder.'
}
$base=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$dll=Join-Path $PSScriptRoot 'TidalBarrier.dll'
# A standalone archive always carries its own DLL. The source checkout may also
# have the individually audited 2.1 release. Preserve -Legacy for 2.0 replays.
$correction=Join-Path $PSScriptRoot 'cadence\release.json'
if(!$Legacy -and !(Test-Path -LiteralPath $dll -PathType Leaf) -and (Test-Path -LiteralPath $correction -PathType Leaf)){
    $version=Get-Content -LiteralPath $correction -Raw -Encoding ascii|ConvertFrom-Json
    $work=Join-Path $base 'build\regional\renewed'
    $published=Join-Path $work 'build\regional\show\unpacked\regional\show\TidalBarrier.dll'
    if(Test-Path -LiteralPath $published -PathType Leaf){
        if((Get-FileHash -LiteralPath $published).Hash -ne $version.assembly){throw 'Tidal 2.1 package mismatch.'}
        $dll=$published
    }else{
        # A source-only clone can regenerate the isolated correction without
        # changing the original study or its frozen policy.
        & python -B (Join-Path $PSScriptRoot 'cadence\generate.py') --fresh
        if($LASTEXITCODE){throw 'Cannot prepare the corrected sources. Use the standalone package.'}
        & (Join-Path $work 'regional\show\Build.ps1') -Game $Game -Mode Release
        $dll=Join-Path $work 'build\regional\show\Release\TidalBarrier.dll'
        & (Join-Path $work 'regional\show\dev\CheckRelease.ps1') -Game $Game -Dll $dll
    }
    Write-Output 'Tidal 2.1.1 / full-cycle road speed and fresh votes'
    if(!$RunRoot){$RunRoot=Join-Path $base 'build\regional\show\live'}
}
if(!(Test-Path -LiteralPath $dll -PathType Leaf)){
    $dll=Join-Path $base 'build\regional\show\Release\TidalBarrier.dll'
    $sources=@(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'src') -File -Filter '*.cs')+@(Get-Item -LiteralPath (Join-Path $PSScriptRoot '..\control\Policy.cs'))
    if(!(Test-Path -LiteralPath $dll -PathType Leaf) -or
       ($sources|Where-Object {$_.LastWriteTimeUtc -gt (Get-Item -LiteralPath $dll).LastWriteTimeUtc})){
        & (Join-Path $PSScriptRoot 'Build.ps1') -Game $Game -Mode Release
    }
    if(!$RunRoot){$RunRoot=Join-Path $base 'build\regional\show\live'}
}
if(!$RunRoot){$RunRoot=Join-Path $base 'runs'}
& (Join-Path $PSScriptRoot 'Install.ps1') -Dll $dll
if(!(Get-Process -Name steam -ErrorAction SilentlyContinue)){
    $client=Join-Path $steam 'steam.exe'
    if(!(Test-Path -LiteralPath $client)){throw 'Please start Steam and try again.'}
    Write-Output 'Starting Steam ...'
    Start-Process -FilePath $client -ArgumentList '-silent' -WindowStyle Hidden
    $timeout=(Get-Date).AddSeconds(90)
    do{
        Start-Sleep -Seconds 1
        $ready=(Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam\ActiveProcess' -ErrorAction SilentlyContinue).ActiveUser
    }while(!$ready -and (Get-Date) -lt $timeout)
    if(!$ready){throw 'Please finish signing in to Steam, then run Tidal again.'}
    Start-Sleep -Seconds 4
}
if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Cities is already running.'}
$stamp=(Get-Date).ToString('yyyyMMdd-HHmmss-fff')
$runDir=Join-Path $RunRoot $stamp
$runDir=(New-Item -ItemType Directory -Path $runDir -ErrorAction Stop).FullName
Set-Content -LiteralPath (Join-Path $runDir 'launch.txt') -Value 'TidalBarrier.v2' -Encoding ascii
Set-Content -LiteralPath (Join-Path $runDir 'options.txt') -Value @($Scene,
    $(if($Truck){'Truck'}else{'Spine'}),$(if($EntryRule){'Entry'}else{'Pair'})) -Encoding ascii
if($AutoPlay){Set-Content -LiteralPath (Join-Path $runDir 'autoplay.txt') -Value $Scene -Encoding ascii}
$gameArgs="-screen-fullscreen 0 -screen-width $Width -screen-height $Height -logFile "+'"'+(Join-Path $runDir 'player.log')+'"'
$previous=@($env:TIDAL_BARRIER,$env:SteamAppId,$env:SteamGameId)
try {
    $env:TIDAL_BARRIER=$runDir
    $env:SteamAppId='255710'
    $env:SteamGameId='255710'
    $style=if($Background){'Hidden'}else{'Normal'}
    $proc=Start-Process -FilePath $exe -WorkingDirectory $Game -ArgumentList $gameArgs -WindowStyle $style -PassThru
} finally {
    $env:TIDAL_BARRIER,$env:SteamAppId,$env:SteamGameId=$previous
}
Write-Output "Tidal / PID $($proc.Id)"
Write-Output "Session files in $runDir"
Write-Output 'Please wait while the built-in scenario loads. Do not open another city.'
$timeout=(Get-Date).AddSeconds(75)
$log=Join-Path $runDir 'session.log'
while(!(Test-Path -LiteralPath $log) -and !$proc.HasExited -and (Get-Date) -lt $timeout) {
    Start-Sleep -Milliseconds 500
}
if(!(Test-Path -LiteralPath $log)){throw "The demo did not attach. See $runDir\player.log."}
Write-Output 'Tidal 2 attached. Use Space to start on the title screen.'
