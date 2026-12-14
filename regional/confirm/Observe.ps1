[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateSet('Bridge','Survey','Cameras')][string]$Mode,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-zA-Z0-9_-]{1,28}$')][string]$Run
)
$ErrorActionPreference='Stop'
if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Leave the existing game alone.'}
$city=Join-Path $env:LOCALAPPDATA 'Colossal Order/Cities_Skylines'
$repo=(Get-Item -LiteralPath (Join-Path $PSScriptRoot '../..')).FullName
$base=Join-Path $repo 'build/regional'
$py=Join-Path $repo '.venv-tidal-check/Scripts/python.exe'
function Get-TidalTrialState {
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
    foreach($key in 'TidalShow','TidalBarrier','TidalSight'){
        $f=Join-Path $city "Addons\Mods\$key\$key.dll"
        $summary[$key]=if(Test-Path -LiteralPath $f -PathType Leaf){(Get-FileHash -LiteralPath $f).Hash}else{''}
    }
    $summary|ConvertTo-Json -Compress
}
$before=Get-TidalTrialState
if($Mode -eq 'Survey'){
    if($Run -cne 'tornado01'){throw 'Wrong survey identifier.'}
    $folder=Join-Path $base $Run
    & (Join-Path $repo 'regional/probe/Invoke-Probe.ps1') -Run $Run -City 'Tornado Country' -Frames 4096
}else{
    if((Get-PSDrive -Name D).Free -lt 15GB){throw 'Insufficient free space for masks.'}
    if($Mode -eq 'Bridge'){
        $category='bridge'
        & $py -BS (Join-Path $repo 'regional/bridge/experiment.py')
    }else{
        $category='confirm'
        & $py -BS (Join-Path $repo 'regional/confirm/trial.py')
    }
    if($LASTEXITCODE){throw 'Paired plan drift.'}
    $folder=Join-Path $base "$category/captures/$Run"
    $instrument=Join-Path $base "$category/probe"
    & (Join-Path $instrument 'capture.ps1') -Run $Run -Plan (Join-Path $instrument 'plan.txt')
}
if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Incomplete study.'}
$after=Get-TidalTrialState
if($before -cne $after){throw 'A save entry or mod changed during the study.'}
$receipt=Join-Path $folder 'unchanged.json'
if(Test-Path -LiteralPath $receipt){throw 'Study receipt exists.'}
[IO.File]::WriteAllText($receipt,$after+[char]10,[Text.Encoding]::ASCII)
Write-Output "Observed $Run without changing the three Tidal mod binaries or local save metadata."
