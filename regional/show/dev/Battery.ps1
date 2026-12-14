# Run the native game serially. Every stage gets a new directory. On any error,
# preserve the whole run and do not start a second city.
[CmdletBinding()]
param(
    [ValidatePattern('^[a-zA-Z0-9_-]+$')][string]$Prefix='demo',
    [string[]]$Tests=@('suite','fault','menu','am','pm'),
    [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
    [string]$Python='python'
)
$ErrorActionPreference='Stop'
$base=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..\build\regional\show'))
$verify=Join-Path $PSScriptRoot '..\verify.py'
$savePath=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Saves'
function Get-TidalLocalSaveIndex {
    if(Test-Path -LiteralPath $savePath){
        Get-ChildItem -LiteralPath $savePath -Force -File -Recurse|Sort-Object FullName |ForEach-Object {
            $_.FullName+'|'+$_.LastWriteTimeUtc.Ticks+'|'+$_.Length
        }
    }
}
$before=@(Get-TidalLocalSaveIndex)
foreach($item in $Tests){
    if($item -notin 'compare','suite','fault','menu','am','pm'){throw 'Unknown test'}
    $name=$Prefix+'-'+$item
    $folder=Join-Path $base $name
    $mode=if($item -in 'am','pm'){'movie'}else{$item}
    $profile=if($item -in 'pm','menu'){'Evening'}else{'Morning'}
    $w=if($mode -eq 'movie'){1920}else{1600}
    $h=if($mode -eq 'movie'){1080}else{900}
    & (Join-Path $PSScriptRoot 'Exercise.ps1') -Name $name -Game $Game -Test $mode -Profile $profile -Width $w -Height $h
    & $Python -B $verify $folder
    if($LASTEXITCODE){throw "Failed post-run checks in $folder"}
    if($mode -eq 'movie'){
        $log=Get-Content -LiteralPath (Join-Path $folder 'session.log') -Raw
        if($log -notmatch 'RECORD (\d+)x(\d+) frames=(\d+) unique=(\d+) fps=30'){
            throw 'No recording marker'
        }
        if($Matches[3] -ne $Matches[4] -or (Get-Item -LiteralPath (Join-Path $folder 'frames.rgb')).Length -ne
           [long]$Matches[1]*[long]$Matches[2]*[long]$Matches[3]*3){throw 'Incomplete RGB recording'}
    }
    $after=@(Get-TidalLocalSaveIndex)
    if(($before -join '|') -cne ($after -join '|')){throw 'Player save metadata changed. Review.'}
    Write-Output "PASS $name, $($after.Count) local save metadata entries unchanged."
}
