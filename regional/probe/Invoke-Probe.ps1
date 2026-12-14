[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]{1,36}$')][string]$Run,
  [ValidatePattern('^[A-Za-z0-9 _-]+$')][string]$City='Fix the Traffic',
  [ValidateRange(512,32768)][int]$Frames=8192,
  [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
  [string]$Workshop='D:\steam\steamapps\workshop\content\255710\1637663252',
  [switch]$CompileOnly
)
$ErrorActionPreference='Stop'
if($Frames%8){throw 'Use a multiple of 8.'}
$outDir=Join-Path $PSScriptRoot '..\..\build\regional'
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
$dll=Join-Path $outDir 'TidalProbe.dll'
$managed=Join-Path $Game 'Cities_Data\Managed'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$references = 'mscorlib','System','System.Core','ICities','UnityEngine','ColossalManaged','Assembly-CSharp','Assembly-CSharp-firstpass' |
    ForEach-Object { "/reference:$managed\$_.dll" }
$api=Join-Path $Workshop 'TMPE.API.dll'
$cs=@(Get-ChildItem -LiteralPath $PSScriptRoot -File -Filter '*.cs'|Sort-Object Name|ForEach-Object FullName)
& $compiler /nologo /target:library /noconfig /nostdlib /optimize+ /codepage:65001 "/out:$dll" $references "/reference:$api" $cs
if($LASTEXITCODE){throw 'Observer build failed.'}
if($CompileOnly){Write-Output 'Observer compiled.';return}
$base=(Get-Item -LiteralPath $outDir).FullName
$folder=Join-Path $base $Run
if(Test-Path -LiteralPath $folder){throw 'Use a new output directory.'}
if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Leave the existing game alone.'}
if(!(Get-Process -Name steam -ErrorAction SilentlyContinue)){throw 'Use the running Steam client.'}
$scenario=Join-Path $Game "Files\Scenarios\$City.crp"
if(!(Test-Path -LiteralPath $scenario -PathType Leaf)){throw 'Missing local scenario.'}
$parent=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Addons\Mods'
$probe=Join-Path $parent 'TidalProbe'
if(Test-Path -LiteralPath $probe){throw 'An existing observer folder needs review.'}
$copy=Join-Path $probe 'TidalProbe.dll'
$hash=(Get-FileHash -LiteralPath $dll).Hash
New-Item -ItemType Directory -Path $folder|Out-Null
Set-Content -LiteralPath (Join-Path $folder 'survey.txt') -Value @($City,"$Frames") -Encoding ascii
$library=Join-Path $managed 'Assembly-CSharp.dll'
@($scenario,$api,$dll,$library)|ForEach-Object {
  [pscustomobject]@{Name=(Split-Path -Leaf $_); SHA256=(Get-FileHash -LiteralPath $_).Hash}
} |Export-Csv -LiteralPath (Join-Path $folder 'versions.csv') -Encoding ascii
New-Item -ItemType Directory -Path $probe|Out-Null
try{
    Copy-Item -LiteralPath $dll -Destination $copy
    if((Get-FileHash -LiteralPath $copy).Hash -ne $hash){throw 'Observer copy mismatch.'}
    $arguments='-screen-fullscreen 0 -screen-width 960 -screen-height 540 -logFile "' + $folder + '\player.log"'
    $proc=Start-Process -FilePath (Join-Path $Game 'Cities.exe') -ArgumentList $arguments -WorkingDirectory $Game -WindowStyle Hidden -PassThru -Environment @{TIDAL_OBSERVER=$folder;SteamAppId='255710';SteamGameId='255710'}
    Write-Output "Passive survey $City in $folder with PID $($proc.Id)"
    if(!$proc.WaitForExit(1160000)){throw 'Check the dedicated process and survey log.'}
    $log=Get-Content -LiteralPath (Join-Path $folder 'survey.log') -Raw -Encoding utf8
    if(!$log.Contains("COMPLETE tick=$Frames ") -or $log.Contains('ERROR') -or !$log.Contains('Exit dedicated survey')){throw "Incomplete observation in $folder"}
    Write-Output "Observed $Frames frames on $City"
} finally {
    if(!(Get-Process -Name Cities -ErrorAction SilentlyContinue)){
        $item=Get-Item -LiteralPath $probe
        $contents=@(Get-ChildItem -LiteralPath $probe -Force)
        if($item.Parent.FullName -eq $parent -and !$item.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -and
           $contents.Count -eq 1 -and $contents[0].FullName -eq $copy -and
           !$contents[0].Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -and (Get-FileHash -LiteralPath $copy).Hash -eq $hash){
            Remove-Item -LiteralPath $copy
            if(@(Get-ChildItem -LiteralPath $probe -Force).Count -eq 0){Remove-Item -LiteralPath $probe}
        }
    }
}
