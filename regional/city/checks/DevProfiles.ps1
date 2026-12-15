# Validate each development configuration without launching the game or changing audio.
[CmdletBinding()]
param([string]$Game='D:\steam\steamapps\common\Cities_Skylines')
$ErrorActionPreference='Stop'
$base=Join-Path ([IO.Path]::GetFullPath("$PSScriptRoot\..\..\..\build\regional\city\guard-check")) ([guid]::NewGuid().ToString("N"))
$source=Join-Path $PSScriptRoot '..\Start-DevGuard.ps1'
$sections=@(
    @('TIDAL_STUDY_OUTPUT','armed.txt','census',960,540,5100000),
    @('TIDAL_OBSERVER','survey.txt','Fix the Traffic',960,540,1120000),
    @('TIDAL_BARRIER','launch.txt','TidalBarrier.v2',1600,900,1730000),
    @('TIDAL_OPTICS','batch.txt','test',960,540,5040000),
    @('TIDAL_SIGHT','launch.txt','TidalSight.v3',1600,900,2660000))
foreach($item in $sections){
    $key,$marker,$label,$width,$height,$limit=$item
    $folder=Join-Path $base ("with space "+$key)
    [void][IO.Directory]::CreateDirectory($folder)
    Set-Content -LiteralPath (Join-Path $folder $marker) -Value $label -Encoding ascii
    $variables=@{}
    $variables[$key]=$folder
    $plan=& $source -Game $Game -Variables $variables -Width $width -Height $height -Plan
    $want="$limit -screen-fullscreen 0 -screen-width $width -screen-height $height -logFile "+'"'+$folder+'\player.log" -- -noaudio'
    if($plan.Trim() -cne $want){throw "Profile mismatch $key"}
    foreach($f in 'player.log','isolation.csv','sound.csv','audio-ok.txt'){
        if(Test-Path -LiteralPath (Join-Path $folder $f)){throw 'Plan must not start a player.'}
    }
    Write-Output "Checked $key"
}
$bad=@{TIDAL_OBSERVER=$base;TIDAL_CITY=$base;TIDAL_SIGHT=$base}
$refused=$false
try {& $source -Game $Game -Variables $bad -Plan}
catch {if($_.Exception.Message -ne 'Specify one background trial.'){throw}; $refused=$true}
if(!$refused){throw 'Mixed profiles accepted'}
Write-Output 'Verified development options and refused mixed profiles. No game started.'
