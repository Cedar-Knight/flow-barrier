[CmdletBinding()]
param(
    [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
    [string]$RunRoot,
    [switch]$AutoPlay,
    [switch]$Dual,
    [switch]$Five,
    [ValidateRange(0,4)][int]$Slot=2,
    [switch]$VerifyFiles,
    [switch]$Cpu,
    [ValidateRange(0,8)][int]$Threads=0,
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
# The source checkout and the standalone package use the same sealed worker.
$assets=$PSScriptRoot
if(!(Test-Path -LiteralPath (Join-Path $assets 'TidalSight.dll') -PathType Leaf)){
    $assets=Join-Path $base 'build\regional\sight\sealed'
    if(!$RunRoot){$RunRoot=Join-Path $base 'build\regional\sight\live'}
}
if(!$RunRoot){$RunRoot=Join-Path $assets 'runs'}
$dll=Join-Path $assets 'TidalSight.dll'
$camera=Join-Path $assets 'camera'
$python=Join-Path $assets 'engine\python.exe'
$script=Join-Path $camera 'worker.py'
$model=Join-Path $camera 'lens.onnx'
$spec=Join-Path $assets 'profile.json'
if(!(Test-Path -LiteralPath $spec -PathType Leaf)){throw 'Sealed model missing. Extract the complete Tidal Sight game package first.'}
$p=Get-Content -LiteralPath $spec -Raw -Encoding UTF8|ConvertFrom-Json
if($p.format -ne 'TidalSight.v3' -or !($p.high -gt $p.low -and $p.low -ge .045 -and $p.high -lt 1)){throw 'Camera profile not valid.'}
if(!$Threads){$Threads=[int]$p.threads}
if($Threads -lt 1 -or $Threads -gt 8){throw 'Bad thread count.'}
$required=@('TidalSight.dll','engine/python.exe','engine/python313._pth','engine/inventory.csv',
            'camera/detect.py','camera/frames.py','camera/optics.py','camera/tracking.py','camera/worker.py','camera/fast.py','camera/lens.onnx')
foreach($key in $required){
    $file=Join-Path $assets $key
    if(!(Test-Path -LiteralPath $file -PathType Leaf) -or (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $p.files.$key){
        throw "Tidal Sight file missing or changed. Extract a fresh copy. $key"
    }
}
$extra=@(Get-ChildItem -LiteralPath $camera -Force|Where-Object {('camera/'+$_.Name) -notin $required})
if($extra.Count){throw 'The isolated camera folder must only contain the supplied worker and model.'}
if($VerifyFiles){
    $engine=Join-Path $assets 'engine'
    $rows=Import-Csv -LiteralPath (Join-Path $engine 'inventory.csv') -Encoding UTF8
    foreach($r in $rows){
        $f=Join-Path $engine $r.file
        if(!(Test-Path -LiteralPath $f -PathType Leaf) -or (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash -ne $r.sha256){
            throw "Runtime verification failed for $($r.file)"
        }
    }
    Write-Output "Verified $($rows.Count) portable runtime files."
}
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
Set-Content -LiteralPath (Join-Path $runDir 'launch.txt') -Value 'TidalSight.v3' -Encoding ascii
$multiple=if($Five){5}else{2}
Set-Content -LiteralPath (Join-Path $runDir 'rig.txt') -Value @($Slot,$multiple) -Encoding ascii
Set-Content -LiteralPath (Join-Path $runDir 'options.txt') -Value @($Scene,'Spine',$(if($Dual -or $Five){'Vision'+$multiple}else{'Vision1'})) -Encoding ascii
$inv=[Globalization.CultureInfo]::InvariantCulture
Set-Content -LiteralPath (Join-Path $runDir 'lens.txt') -Value @($Threads,([double]$p.high).ToString($inv),([double]$p.low).ToString($inv)) -Encoding ascii
$device=if($Cpu){'cpu'}else{[string]$p.device}
if($device -notin @('cpu','npu','auto')){throw 'Invalid device in camera profile.'}
Set-Content -LiteralPath (Join-Path $runDir 'device.txt') -Encoding ascii -Value $device
Copy-Item -LiteralPath $spec -Destination $runDir
if($AutoPlay){Set-Content -LiteralPath (Join-Path $runDir 'autoplay.txt') -Value $Scene -Encoding ascii}
$gameArgs="-screen-fullscreen 0 -screen-width $Width -screen-height $Height -logFile "+'"'+(Join-Path $runDir 'player.log')+'"'
$previous=@($env:TIDAL_SIGHT,$env:TIDAL_OPTICAL_HOST,$env:TIDAL_OPTICAL_SCRIPT,$env:TIDAL_OPTICAL_ONNX,$env:SteamAppId,$env:SteamGameId)
try {
    $env:TIDAL_SIGHT=$runDir
    $env:TIDAL_OPTICAL_HOST=$python
    $env:TIDAL_OPTICAL_SCRIPT=$script
    $env:TIDAL_OPTICAL_ONNX=$model
    $env:SteamAppId='255710'
    $env:SteamGameId='255710'
    $style=if($Background){'Hidden'}else{'Normal'}
    $proc=Start-Process -FilePath $exe -WorkingDirectory $Game -ArgumentList $gameArgs -WindowStyle $style -PassThru
} finally {
    $env:TIDAL_SIGHT,$env:TIDAL_OPTICAL_HOST,$env:TIDAL_OPTICAL_SCRIPT,$env:TIDAL_OPTICAL_ONNX,$env:SteamAppId,$env:SteamGameId=$previous
}
Write-Output "Tidal Sight / PID $($proc.Id)"
Write-Output "Session files in $runDir"
Write-Output 'Please wait while the built-in scenario loads. Do not open another city.'
$timeout=(Get-Date).AddSeconds(75)
$log=Join-Path $runDir 'session.log'
while(!(Test-Path -LiteralPath $log) -and !$proc.HasExited -and (Get-Date) -lt $timeout) {
    Start-Sleep -Milliseconds 500
}
if(!(Test-Path -LiteralPath $log)){throw "The demo did not attach. See $runDir\player.log."}
Write-Output 'Tidal Sight attached. Space starts the comparison. M shows the sensor. C changes your view.'
