# Runs one extracted retail build in a fresh dedicated game. No playback DLL.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Package,
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name='release',
    [ValidateSet('Morning','Evening','Balanced')][string]$Scene='Evening',
    [string]$Game='D:\steam\steamapps\common\Cities_Skylines'
)
$ErrorActionPreference='Stop'
if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Do not touch the open game.'}
if(!(Get-Process -Name steam -ErrorAction SilentlyContinue)){throw 'Use Steam first.'}
$here=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
$base=Join-Path $here ('build\regional\show\'+$Name)
if(Test-Path -LiteralPath $base){throw 'Use an unused session root.'}
$packagePath=(Get-Item -LiteralPath $Package).FullName
$show=Join-Path $packagePath 'regional\show'
$bin=Join-Path $show 'TidalBarrier.dll'
& (Join-Path $PSScriptRoot 'CheckRelease.ps1') -Dll $bin -Game $Game
& (Join-Path $PSScriptRoot 'TestInstall.ps1') -Package $packagePath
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
$before=@(Get-TidalSaveStamp)
& powershell.exe -NoLogo -NoProfile -NonInteractive -File (Join-Path $show 'Launch.ps1') -RunRoot $base -Background -AutoPlay -Scene $Scene -Game $Game
if($LASTEXITCODE){throw 'Launch failed'}
$folders=@(Get-ChildItem -LiteralPath $base -Directory)
if($folders.Count -ne 1){throw 'Unexpected launch directory'}
$folder=$folders[0].FullName
& (Join-Path $PSScriptRoot 'Stamp.ps1') -Folder $folder -Game $Game -Mode Release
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
if(!$finished){throw "Review $folder"}
Write-Output "Completed release. $($after.Count) local save metadata entries unchanged. TidalShow $oldHash"
Write-Output $folder
