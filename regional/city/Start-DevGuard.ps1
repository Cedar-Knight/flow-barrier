# Background development only. Interactive Launch.ps1 and Play.ps1 never call this.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Game,
    [Parameter(Mandatory)][hashtable]$Variables,
    [int]$Width=960,[int]$Height=540,
    [switch]$Plan
)
$ErrorActionPreference='Stop'
$keys=@('TIDAL_STUDY_OUTPUT','TIDAL_OBSERVER','TIDAL_BARRIER','TIDAL_OPTICS','TIDAL_SIGHT')
$chosen=@($keys|Where-Object {$Variables[$_]})
if($chosen.Count -ne 1){throw 'Specify one background trial.'}
$envCopy=@{}
foreach($k in $Variables.Keys){$envCopy[$k]=$Variables[$k]}
$root=(Get-Item -LiteralPath $envCopy[$chosen[0]]).FullName
if($Width -lt 1 -or $Height -lt 1){throw 'Unsupported screen size.'}
if(!$Plan -and (Get-Process -Name Cities -ErrorAction SilentlyContinue)){throw 'Leave the current game alone.'}
if(!(Test-Path -LiteralPath (Join-Path $Game 'Cities.exe') -PathType Leaf)){throw 'Missing game executable.'}
foreach($k in ($keys+'TIDAL_CITY')){
    if($k -ne $chosen[0]){$envCopy[$k]=$null}
}
$envCopy[$chosen[0]]=$root
$envCopy.TIDAL_DEV_TRIAL=$chosen[0]
$envCopy.TIDAL_DEV_WIDTH="$Width"
$envCopy.TIDAL_DEV_HEIGHT="$Height"
$envCopy.SteamAppId='255710'
$envCopy.SteamGameId='255710'
$exe=Join-Path $root 'TidalQuiet.exe'
if(Test-Path -LiteralPath $exe){throw 'Choose a new trial directory.'}
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:exe /optimize+ /define:TIDAL_DEV_TRIAL "/out:$exe" "$PSScriptRoot\Desktop.cs" "$PSScriptRoot\Audio.cs" "$PSScriptRoot\DevTrial.cs"|Out-Host
if($LASTEXITCODE){throw 'Unable to compile the process audio guard.'}
$mode=if($Plan){'Plan'}else{'Dev'}
$log=Join-Path $root 'quiet.log'
$errorFile=Join-Path $root 'quiet-error.log'
$watcher=Start-Process -FilePath $exe -WorkingDirectory $root -ArgumentList @(('"'+$Game+'"'),$mode) -Environment $envCopy -PassThru -WindowStyle Hidden -RedirectStandardOutput $log -RedirectStandardError $errorFile
if($Plan){
    if(!$watcher.WaitForExit(15000) -or $watcher.ExitCode -ne 0){throw "Invalid quiet profile. Review $errorFile."}
    $watcher.WaitForExit()
    Get-Content -LiteralPath $log -Raw
    return
}
# Only the guard starts Cities. Its handle lasts through process exit and
# the final restoration read. Never fall back to a direct launch.
$timer=[Diagnostics.Stopwatch]::StartNew()
$confirmation=Join-Path $root 'audio-ok.txt'
while(!(Test-Path -LiteralPath $confirmation -PathType Leaf)){
    if($watcher.WaitForExit(120)){throw "No private session or mute confirmation. Review $errorFile and $log."}
    if($timer.Elapsed.TotalSeconds -gt 30){
        Set-Content -LiteralPath (Join-Path $root 'stop.txt') -Value stop -Encoding ascii
        throw "No PID mute confirmation. Stop requested. The guard remains active. Review $root"
    }
}
$target=Get-Content -LiteralPath $confirmation -First 1
if($target -notmatch '^\d+$'){throw "Invalid PID confirmation in $root"}
Write-Host "Dedicated background Cities.exe PID $target muted. Logs in $root"
return $watcher
