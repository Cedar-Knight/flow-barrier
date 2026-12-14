[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]{1,36}$')][string]$Run,
  [string]$Plan,
  [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
  [switch]$CompileOnly
)
$ErrorActionPreference='Stop'

$outDir=Join-Path $PSScriptRoot '..\..\build\regional\vision'
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
$dll=Join-Path $outDir 'TidalOptics.dll'
$managed=Join-Path $Game 'Cities_Data\Managed'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$references = 'mscorlib','System','System.Core','ICities','UnityEngine','ColossalManaged','Assembly-CSharp','Assembly-CSharp-firstpass' |
    ForEach-Object { "/reference:$managed\$_.dll" }
$sources=Join-Path $PSScriptRoot 'game'
$cs=@(Get-ChildItem -LiteralPath $sources -File -Filter '*.cs'|Sort-Object Name|ForEach-Object FullName)
& $compiler /nologo /target:library /noconfig /nostdlib /optimize+ /codepage:65001 "/out:$dll" $references $cs
if($LASTEXITCODE){throw 'Median camera build failed.'}
if($CompileOnly){Write-Output 'Median camera compiled.';return}
$base=(Get-Item -LiteralPath $outDir).FullName
$folder=Join-Path $base $Run
if(Test-Path -LiteralPath $folder){throw 'Use a new output directory.'}
if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Leave the existing game alone.'}
if(!(Get-Process -Name steam -ErrorAction SilentlyContinue)){throw 'Use the running Steam client.'}
$lines=@(Get-Content -LiteralPath $Plan -Encoding UTF8)
if($lines.Count -lt 2 -or $lines[0] -notmatch '^[A-Za-z0-9 _-]+$'){throw 'Invalid batch.'}
$City=$lines[0]
$scenario=Join-Path $Game "Files\Scenarios\$City.crp"
if(!(Test-Path -LiteralPath $scenario -PathType Leaf)){throw 'Missing local scenario.'}
$parent=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Addons\Mods'
$probe=Join-Path $parent 'TidalOptics'
if(Test-Path -LiteralPath $probe){throw 'An existing median camera folder needs review.'}
$copy=Join-Path $probe 'TidalOptics.dll'
$hash=(Get-FileHash -LiteralPath $dll).Hash
New-Item -ItemType Directory -Path $folder|Out-Null
Set-Content -LiteralPath (Join-Path $folder 'batch.txt') -Value $lines -Encoding ascii
$library=Join-Path $managed 'Assembly-CSharp.dll'
(@($scenario,$dll,$library)+$cs)|ForEach-Object {
  [pscustomobject]@{Name=(Split-Path -Leaf $_); SHA256=(Get-FileHash -LiteralPath $_).Hash}
} |Export-Csv -LiteralPath (Join-Path $folder 'versions.csv') -Encoding ascii
New-Item -ItemType Directory -Path $probe|Out-Null
try{
    Copy-Item -LiteralPath $dll -Destination $copy
    if((Get-FileHash -LiteralPath $copy).Hash -ne $hash){throw 'Median camera copy mismatch.'}
    $arguments='-screen-fullscreen 0 -screen-width 960 -screen-height 540 -logFile "' + $folder + '\player.log"'
    $proc=Start-Process -FilePath (Join-Path $Game 'Cities.exe') -ArgumentList $arguments -WorkingDirectory $Game -WindowStyle Hidden -PassThru -Environment @{TIDAL_OPTICS=$folder;SteamAppId='255710';SteamGameId='255710'}
    Write-Output "Median capture $City in $folder with PID $($proc.Id)"
    if(!$proc.WaitForExit(5100000)){throw 'Check the dedicated process and capture log.'}
    $log=Get-Content -LiteralPath (Join-Path $folder 'capture.log') -Raw -Encoding utf8
    if(!$log.Contains("COMPLETE sessions=$($lines.Count-1)") -or $log.Contains('ERROR') -or !$log.Contains('Exit dedicated study')){throw "Incomplete observation in $folder"}
    Write-Output "Captured $($lines.Count-1) sequences on $City"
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
