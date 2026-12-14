[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-zA-Z0-9_-]+$')][string]$Name,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-zA-Z0-9_-]+$')][string]$Model,
    [string]$Cases='Morning,1',
    [ValidateRange(1,1000000)][int]$Seed=3917,
    [ValidateRange(0,4)][int]$Slot=2,
    [switch]$Dense,
    [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
    [ValidateRange(1,8)][int]$Threads=2,
    [ValidateRange(1,5)][int]$Workers=1,
    [double]$High=.28,[double]$Low=.09,
    [ValidateRange(960,3840)][int]$Width=1600,
    [ValidateRange(540,2160)][int]$Height=900,
    [ValidateSet('npu','cpu','auto')][string]$Device='cpu',
    [string]$Runtime='optic5',
    [switch]$Audit,[switch]$Movie,[switch]$Exercise,[switch]$Fault,[switch]$DropCamera
)
$ErrorActionPreference='Stop'
if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Existing game left untouched.'}
if(!(Get-Process -Name steam -ErrorAction SilentlyContinue)){throw 'Use the running Steam client.'}
if(!$Runtime -or $Runtime -notmatch '^[a-zA-Z0-9_-]+$'){throw 'Runtime directory'}
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
$base=Join-Path $root 'build\regional\sight'
$camera=Join-Path $root 'regional\vision'
$city=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines'
function Get-TidalPlayerState {
    $savePath=Join-Path $city 'Saves'
    $files=@()
    if(Test-Path -LiteralPath $savePath){
        $files=@(Get-ChildItem -LiteralPath $savePath -File -Recurse -Force|Sort-Object FullName|ForEach-Object {
            $_.FullName+'|'+$_.LastWriteTimeUtc.Ticks+'|'+$_.Length
        })
    }
    $hash=[Security.Cryptography.SHA256]::Create()
    try{$stamp=[BitConverter]::ToString($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes(($files -join '|')))).Replace('-','')}
    finally{$hash.Dispose()}
    $summary=[ordered]@{save_files=$files.Count;save_metadata=$stamp}
    foreach($key in 'TidalShow','TidalBarrier'){
        $f=Join-Path $city "Addons\Mods\$key\$key.dll"
        $summary[$key]=if(Test-Path -LiteralPath $f -PathType Leaf){(Get-FileHash -LiteralPath $f).Hash}else{''}
    }
    $summary|ConvertTo-Json -Compress
}
$previousPlayerState=Get-TidalPlayerState
$folder=Join-Path $base $Name
$settings=$Cases.Split(';')
if(!$settings.Count -or $settings.Count -gt 12 -or ($Movie -and $settings.Count -gt 1)){throw 'Count'}
$multiple=if($Dense){5}else{2}
foreach($c in $settings){
    if($c -notmatch '^(Morning|Evening|Balanced),[125]$' -or [int]$c.Split(',')[1] -notin @(1,$multiple)){throw "Invalid run $c"}
}
if(Test-Path -LiteralPath $folder){throw 'Choose a fresh run folder.'}
if(!($High -gt $Low -and $Low -ge .045 -and $High -lt 1)){throw 'Invalid confidence gates'}
$isCounter=$Model -eq 'counters'
if($isCounter -and ($Movie -or $Fault -or $Exercise -or $DropCamera -or $Audit)){
    throw 'Use the counter harness only for independent physical measurement.'
}
if($Device -ne 'cpu' -and $Workers -ne 1){throw 'Use a single serial request stream on NPU.'}
$mode=if($isCounter){'Reference'}else{'Test'}
$weights=Join-Path $root "build\regional\vision\models\$Model\lens.onnx"
$python=Join-Path $base "$Runtime\python.exe"
if(!$isCounter -and (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath $weights))){throw 'Local model and runtime required.'}
& (Join-Path $PSScriptRoot '..\Build.ps1') -Mode $mode -Game $Game -Install
[void][IO.Directory]::CreateDirectory($folder)
$isolated=Join-Path $folder 'inference'
if(!$isCounter){
    [void][IO.Directory]::CreateDirectory($isolated)
    foreach($source in 'detect','frames','optics','tracking','worker','fast'){
        Copy-Item -LiteralPath (Join-Path $camera "$source.py") -Destination $isolated
    }
    Copy-Item -LiteralPath $weights -Destination $isolated
}else{
    Set-Content -LiteralPath (Join-Path $folder 'physical-counters.txt') -Value 'Physical counter reference' -Encoding ascii
}
$installed=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Addons\Mods\TidalSight\TidalSight.dll'
$dll=Join-Path $base "$mode\TidalSight.dll"
if((Get-FileHash -LiteralPath $installed).Hash -ne (Get-FileHash -LiteralPath $dll).Hash){throw 'Installed DLL mismatch'}
$src=Join-Path $PSScriptRoot '..\src'
$log=@('file,sha256')
$local=@((Get-Item -LiteralPath $dll),(Get-Item -LiteralPath (Join-Path $PSScriptRoot 'Playback.cs')),
         (Get-Item -LiteralPath (Join-Path $base 'generated\manifest.json')),
         (Get-Item -LiteralPath (Join-Path $PSScriptRoot '..\compose.py')))
if($isCounter){
    $local+=@(Get-ChildItem -LiteralPath (Join-Path $base 'counter-source') -File)
}else{
    $local+=@((Get-Item -LiteralPath (Join-Path $PSScriptRoot 'ExposureCheck.cs')),
         (Get-Item -LiteralPath (Join-Path $base "$Runtime\inventory.csv")))+
       @(Get-ChildItem -LiteralPath $src -File -Filter '*.cs')+@(Get-ChildItem -LiteralPath $isolated -File)
}
foreach($f in $local|Sort-Object Name){
    $k=$f.FullName.Substring($root.Length+1).Replace('\','/')
    $log+=($k+','+(Get-FileHash -LiteralPath $f.FullName).Hash)
}
foreach($lib in 'ICities','UnityEngine','ColossalManaged','Assembly-CSharp','Assembly-CSharp-firstpass'){
    $log+=("engine/$lib.dll,"+(Get-FileHash -LiteralPath (Join-Path $Game "Cities_Data\Managed\$lib.dll")).Hash)
}
Set-Content -LiteralPath (Join-Path $folder 'build-id.csv') -Value $log -Encoding ascii
Set-Content -LiteralPath (Join-Path $folder 'launch.txt') -Value 'TidalSight.v3' -Encoding ascii
Set-Content -LiteralPath (Join-Path $folder 'lineup.txt') -Value $settings -Encoding ascii
Set-Content -LiteralPath (Join-Path $folder 'seed.txt') -Value $Seed -Encoding ascii
Set-Content -LiteralPath (Join-Path $folder 'rig.txt') -Value @($Slot,$multiple) -Encoding ascii
$initial=$settings[0].Split(',')
Set-Content -LiteralPath (Join-Path $folder 'options.txt') -Value @($initial[0],'Spine',('Vision'+$initial[1])) -Encoding ascii
$inv=[Globalization.CultureInfo]::InvariantCulture
if(!$isCounter){
Set-Content -LiteralPath (Join-Path $folder 'lens.txt') -Value @($Threads,$High.ToString($inv),$Low.ToString($inv)) -Encoding ascii
Set-Content -LiteralPath (Join-Path $folder 'workers.txt') -Value $Workers -Encoding ascii
Set-Content -LiteralPath (Join-Path $folder 'device.txt') -Value $Device -Encoding ascii
if($Audit){Set-Content -LiteralPath (Join-Path $folder 'sensor-audit.txt') -Value 'RGB' -Encoding ascii}
if($Movie){Set-Content -LiteralPath (Join-Path $folder 'record.txt') -Value 'synchronized' -Encoding ascii}
if($Exercise){Set-Content -LiteralPath (Join-Path $folder 'exercise.txt') -Value 'exercise' -Encoding ascii}
if($Fault){Set-Content -LiteralPath (Join-Path $folder 'fault.txt') -Value 'lost confirmation' -Encoding ascii}
if($DropCamera){Set-Content -LiteralPath (Join-Path $folder 'drop-camera.txt') -Value 'invalid input' -Encoding ascii}
$envs=@{SteamAppId='255710';SteamGameId='255710';TIDAL_SIGHT=$folder;
        TIDAL_OPTICAL_HOST=$python;TIDAL_OPTICAL_SCRIPT=(Join-Path $isolated 'worker.py');
        TIDAL_OPTICAL_ONNX=(Join-Path $isolated 'lens.onnx')}
    $readyMessage='RGB worker ready'
}else{
    $envs=@{SteamAppId='255710';SteamGameId='255710';TIDAL_SIGHT=$folder;
        TIDAL_OPTICAL_HOST=$null;TIDAL_OPTICAL_SCRIPT=$null;TIDAL_OPTICAL_ONNX=$null}
    $readyMessage='Physical counters ready'
}
$argsList="-screen-fullscreen 0 -screen-width $Width -screen-height $Height -logFile " + '"' + $folder + '\player.log"'
$proc=Start-Process -FilePath (Join-Path $Game 'Cities.exe') -ArgumentList $argsList -WorkingDirectory $Game -WindowStyle Hidden -PassThru -Environment $envs
Write-Output "Tidal Sight test $Name PID $($proc.Id)"
$watch=[Diagnostics.Stopwatch]::StartNew()
$session=Join-Path $folder 'session.log'
$stop=Join-Path $folder 'stop.txt'
while(!$proc.WaitForExit(2500)){
    if((Test-Path -LiteralPath $session) -and !(Test-Path -LiteralPath $stop)){
        $tail=Get-Content -LiteralPath $session -Tail 30 -Encoding utf8 -ErrorAction SilentlyContinue
        if((($tail -join [Environment]::NewLine) -cmatch 'ERROR |TEST TIMEOUT|Optics fault') -or $watch.Elapsed.TotalSeconds -gt 2660){
            Set-Content -LiteralPath $stop -Encoding ascii -Value 'stop'
        }
    }
    if($watch.Elapsed.TotalSeconds -gt 2780){throw "Review the dedicated session in $folder"}
}
$run=Get-Content -LiteralPath $session -Raw -Encoding utf8
if($run.Contains('ERROR') -or $run.Contains('TEST TIMEOUT') -or !$run.Contains($readyMessage) -or
   ([regex]::Matches($run,'COMPLETE round=').Count -ne $settings.Count) -or !$run.Contains('Exit dedicated session')){
    throw "Check $folder"
}
$afterPlayerState=Get-TidalPlayerState
if($previousPlayerState -cne $afterPlayerState){throw 'Save metadata or comparison mod changed during the experiment.'}
Set-Content -LiteralPath (Join-Path $folder 'unchanged.json') -Encoding ascii -Value $afterPlayerState
Write-Output "$Name passed launch, completion, save metadata and control version checks."
