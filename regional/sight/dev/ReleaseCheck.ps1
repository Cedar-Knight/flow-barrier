# Runs one extracted retail build in a fresh dedicated game. No playback DLL.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Package,
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='release',
    [ValidateSet('Morning','Evening','Balanced')][string]$Scene='Evening',
    [switch]$Cpu,
    [switch]$Project,
    [string]$Game='D:\steam\steamapps\common\Cities_Skylines'
)
$ErrorActionPreference='Stop'
if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Do not touch the open game.'}
if(!(Get-Process -Name steam -ErrorAction SilentlyContinue)){throw 'Use Steam first.'}
$here=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
$base=Join-Path $here ('build\regional\sight\'+$Name)
if(Test-Path -LiteralPath $base){throw 'Use an unused session root.'}
$packagePath=(Get-Item -LiteralPath $Package).FullName
$show=$packagePath
$launcher=if($Project){(Get-Item -LiteralPath (Join-Path $PSScriptRoot '..')).FullName}else{$show}
$bin=Join-Path $show 'TidalSight.dll'
& (Join-Path $PSScriptRoot 'CheckRelease.ps1') -Dll $bin -Game $Game
if(!$Project){& (Join-Path $PSScriptRoot 'TestInstall.ps1') -Package $packagePath}
$local=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines'
function Get-TidalSaveStamp {
    $saves=Join-Path $local 'Saves'
    if(Test-Path -LiteralPath $saves){
        Get-ChildItem -LiteralPath $saves -Recurse -Force -File | Sort-Object FullName | ForEach-Object {
            $_.FullName+'|'+$_.LastWriteTimeUtc.Ticks+'|'+$_.Length
        }
    }
}
$old=Join-Path $local 'Addons\Mods\TidalShow\TidalShow.dll'
$oldHash=if(Test-Path -LiteralPath $old){(Get-FileHash -LiteralPath $old).Hash}else{''}
$barrier=Join-Path $local 'Addons\Mods\TidalBarrier\TidalBarrier.dll'
$barrierHash=if(Test-Path -LiteralPath $barrier){(Get-FileHash -LiteralPath $barrier).Hash}else{''}
$before=@(Get-TidalSaveStamp)
$flags=@('-VerifyFiles')
if($Cpu){$flags+='-Cpu'}
& powershell.exe -NoLogo -NoProfile -NonInteractive -File (Join-Path $launcher 'Launch.ps1') -RunRoot $base -Background -AutoPlay -Scene $Scene -Game $Game @flags
if($LASTEXITCODE){throw 'Launch failed'}
$folders=@(Get-ChildItem -LiteralPath $base -Directory)
if($folders.Count -ne 1){throw 'Unexpected launch directory'}
$folder=$folders[0].FullName
$profile=Get-Content -LiteralPath (Join-Path $folder 'profile.json') -Raw -Encoding utf8|ConvertFrom-Json
if($profile.files.'TidalSight.dll' -ne (Get-FileHash -LiteralPath $bin).Hash){throw 'Launched a different build'}
$target=if($Cpu){'cpu'}else{$profile.device}
if($target -ne (Get-Content -LiteralPath (Join-Path $folder 'device.txt') -Encoding ascii)){throw 'Device selection error'}
& (Join-Path $PSScriptRoot 'CheckRelease.ps1') -Dll $bin -Game $Game -Installed
$session=Join-Path $folder 'session.log'
$stop=Join-Path $folder 'stop.txt'
$watch=[Diagnostics.Stopwatch]::StartNew()
$finished=$false
$process=Get-Process -Name Cities
if(@($process).Count -ne 1 -or $process.StartTime.ToUniversalTime() -lt $folders[0].CreationTimeUtc.AddSeconds(-1)){
    throw 'Cannot identify the dedicated process.'
}
while(!$process.WaitForExit(1200)){
    $log=Get-Content -LiteralPath $session -Encoding utf8 -Raw -ErrorAction SilentlyContinue
    if($log -and $log.Contains('COMPLETE round=1') -and (Test-Path -LiteralPath (Join-Path $folder "run-01-$Scene\result.csv"))){
        $finished=$true
    }
    if(!(Test-Path -LiteralPath $stop) -and ($finished -or $log -cmatch 'ERROR' -or $watch.Elapsed.TotalSeconds -gt 470)){
        Set-Content -LiteralPath $stop -Encoding ascii -Value stop
    }
    if($watch.Elapsed.TotalSeconds -gt 600){throw "Review $folder"}
}
$after=@(Get-TidalSaveStamp)
if(($before -join '|') -cne ($after -join '|')){throw 'Player save metadata changed. Review.'}
if($oldHash -and $oldHash -cne (Get-FileHash -LiteralPath $old).Hash){throw '1.0 build mismatch.'}
if($barrierHash -and $barrierHash -cne (Get-FileHash -LiteralPath $barrier).Hash){throw '2.1 build mismatch.'}
if(!$finished){throw "Review $folder"}
$all=Get-Content -LiteralPath $session -Raw -Encoding UTF8
if($all -notmatch 'RGB worker ready' -or $all -notmatch 'Optical worker device (cpu|npu)' -or
   $all -match 'Optics fault|ERROR |TEST TIMEOUT' -or ($Cpu -and $all -notmatch 'Optical worker device cpu')){throw 'Read the worker log.'}
& (Join-Path $here '.venv-tidal-vision\Scripts\python.exe') -B (Join-Path $PSScriptRoot '..\verify.py') $folder --save (Join-Path $folder 'verified.json')
if($LASTEXITCODE){throw 'Release travel or input check failed'}
$deviceMatch=[regex]::Matches($all,'Optical worker device (cpu|npu)')
if(!$deviceMatch.Count -or @($deviceMatch|ForEach-Object {$_.Groups[1].Value}|Sort-Object -Unique).Count -ne 1){throw 'Ambiguous worker device'}
$saveHasher=[Security.Cryptography.SHA256]::Create()
try{$metadata=[BitConverter]::ToString($saveHasher.ComputeHash([Text.Encoding]::UTF8.GetBytes(($after -join '|')))).Replace('-','')}
finally{$saveHasher.Dispose()}
$proof=[ordered]@{
    scene=$Scene;requested=$target;device=$deviceMatch[0].Groups[1].Value
    project=[bool]$Project;verified_files=$true
    TidalSight=(Get-FileHash -LiteralPath $bin).Hash
    TidalShow=$oldHash;TidalBarrier=$barrierHash
    save_files=$after.Count;save_metadata=$metadata
    session=(Get-FileHash -LiteralPath $session).Hash
    assessment=(Get-FileHash -LiteralPath (Join-Path $folder 'verified.json')).Hash
    options=(Get-FileHash -LiteralPath (Join-Path $folder 'profile.json')).Hash
}
$proof|ConvertTo-Json | Set-Content -LiteralPath (Join-Path $folder 'retail.json') -Encoding ascii
Write-Output "Preserved TidalBarrier $barrierHash"
Write-Output "Completed release. $($after.Count) local save metadata entries unchanged. TidalShow $oldHash"
Write-Output $folder
