[CmdletBinding()]
param([ValidateSet('Release','Test','Survey')][string]$Mode='Release',
      [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
      [switch]$Install)
$ErrorActionPreference='Stop'
$work=Join-Path $PSScriptRoot "..\build\demo"
$lib=Join-Path $Game 'Cities_Data\Managed'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$refs='mscorlib','System','System.Core','ICities','ColossalManaged','UnityEngine','Assembly-CSharp','Assembly-CSharp-firstpass'|
  ForEach-Object { '/reference:' + (Join-Path $lib "$_.dll") }
if(!(Test-Path -LiteralPath (Join-Path $lib 'ICities.dll'))) {throw 'Select the Cities: Skylines 1 installation.'}
if($Install -and (Get-Process -Name Cities -ErrorAction SilentlyContinue)){throw 'Please close the open Cities session before installing a build.'}
$folder=Join-Path $work $Mode
New-Item -ItemType Directory -Path $folder -Force|Out-Null
$dll=Join-Path $folder 'TidalShow.dll'
$code=@(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'src') -Filter '*.cs' -File|Sort-Object Name|ForEach-Object FullName)
if($Mode -eq 'Survey'){$code=@('/define:SURVEY', (Join-Path $PSScriptRoot 'src\Host.cs'), (Join-Path $PSScriptRoot 'dev\Survey.cs'))}
if($Mode -eq 'Test'){$code+=@('/define:SHOW_TEST',(Join-Path $PSScriptRoot 'dev\Playback.cs'),(Join-Path $PSScriptRoot 'dev\MenuSmoke.cs'))}
& $compiler /target:library /noconfig /nostdlib /nologo /codepage:65001 /optimize+ "/out:$dll" $refs $code
if($LASTEXITCODE){throw 'Compiler returned an error.'}
Write-Output "Built $Mode $((Get-Item -LiteralPath $dll).Length) bytes"
if ($Install) { & (Join-Path $PSScriptRoot 'Install.ps1') -Dll $dll }
