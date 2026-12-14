[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateSet('train','development','evaluation','recovery')][string]$Stage,
    [string]$Tag='02'
)
$ErrorActionPreference='Stop'
if($Tag -notmatch '^[A-Za-z0-9]+$'){throw 'Batch suffix'}
# Keep the pre-registered scene and lens lines byte-for-byte. Reset only between
# complete sequences to bound in-game scenario time and modal interruptions.
function Invoke-OpticalSequenceGroup([string]$City,[int]$First,[int]$Last,[string]$Prefix){
    $plan=Get-Content -LiteralPath (Join-Path $PSScriptRoot "plans\$City.txt")
    if($Last -ge $plan.Length -or $First -lt 1 -or $First -gt $Last){throw 'Range'}
    $name=$Prefix+'-'+$City+$Tag+$First
    $file=Join-Path $PSScriptRoot "..\..\build\regional\vision\$name.txt"
    if(Test-Path -LiteralPath $file){throw 'Use a fresh batch suffix.'}
    Set-Content -LiteralPath $file -Value (@($plan[0])+$plan[$First..$Last]) -Encoding ascii
    & (Join-Path $PSScriptRoot 'capture.ps1') -Run $name -Plan $file
}
if($Stage -eq 'train'){Invoke-OpticalSequenceGroup 'fix' 1 3 'train';Invoke-OpticalSequenceGroup 'fix' 4 6 'train'}
if($Stage -in 'train','recovery'){
    Invoke-OpticalSequenceGroup 'fix' 7 9 'train'
    Invoke-OpticalSequenceGroup 'ferry' 1 4 'train'
    Invoke-OpticalSequenceGroup 'ferry' 5 8 'train'
}
if($Stage -in 'development','recovery'){
    Invoke-OpticalSequenceGroup 'garden' 1 3 'dev'
    Invoke-OpticalSequenceGroup 'garden' 4 5 'dev'
}
if($Stage -eq 'evaluation'){
    $python=Join-Path $PSScriptRoot '..\..\.venv-tidal-vision\Scripts\python.exe'
    & $python -B (Join-Path $PSScriptRoot 'freeze.py')
    if($LASTEXITCODE){throw 'Record the optical configuration before collecting the reserved scenes.'}
    foreach($city in 'crew','dam'){
        Invoke-OpticalSequenceGroup $city 1 3 'test'
        Invoke-OpticalSequenceGroup $city 4 5 'test'
    }
}
