[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Folder,
    [ValidateSet('Release','Test')][string]$Mode='Test',
    [string]$Game='D:\steam\steamapps\common\Cities_Skylines'
)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
$output=Join-Path $Folder 'build-id.csv'
if(Test-Path -LiteralPath $output){throw 'Session already stamped.'}
$bin=Join-Path $root ("build\regional\show\"+$Mode+"\TidalBarrier.dll")
$local=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Addons\Mods'
$installed=Join-Path $local "TidalBarrier\TidalBarrier.dll"
if((Get-FileHash -LiteralPath $bin).Hash -ne (Get-FileHash -LiteralPath $installed).Hash){
    throw 'Different module in dedicated game'
}
$marker=(Get-Item -LiteralPath $bin).LastWriteTimeUtc
$lines=@('mode,name,sha256')
$lines+=("$Mode,TidalBarrier.dll,"+(Get-FileHash -LiteralPath $bin).Hash)
$src=@(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot '..\src') -File -Filter '*.cs')+
    @(Get-Item -LiteralPath (Join-Path $PSScriptRoot '..\..\control\Policy.cs'))
if($Mode -eq 'Test'){
    $src+=@('Playback.cs','MenuSmoke.cs')|ForEach-Object {Get-Item -LiteralPath (Join-Path $PSScriptRoot $_)}
}
foreach($f in $src|Sort-Object Name){
    if($f.LastWriteTimeUtc -gt $marker){throw "Rebuild after editing $($f.Name)"}
    $name=$f.FullName.Substring($root.Length+1).Replace('\','/')
    $lines+=("$Mode,$name,"+(Get-FileHash -LiteralPath $f.FullName).Hash)
}
foreach($lib in ('ICities','UnityEngine','ColossalManaged','Assembly-CSharp','Assembly-CSharp-firstpass')){
    $lines+=("Engine,$lib.dll,"+(Get-FileHash -LiteralPath (Join-Path $Game "Cities_Data\Managed\$lib.dll")).Hash)
}
Set-Content -LiteralPath $output -Value $lines -Encoding ascii
