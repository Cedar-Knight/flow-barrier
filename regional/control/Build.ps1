[CmdletBinding()]
param(
 [string]$Out
)
$ErrorActionPreference='Stop'
if(!$Out){$Out=Join-Path $PSScriptRoot '..\..\build\regional\control'}
$Out=[IO.Path]::GetFullPath($Out)
[void][IO.Directory]::CreateDirectory($Out)
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$policy=Join-Path $Out 'TidalDecision.dll'
$exe=Join-Path $Out 'Region.exe'
$options=@('/nologo','/noconfig','/codepage:65001','/warnaserror+','/optimize+','/reference:System.dll','/reference:System.Core.dll')
& $compiler @options /target:library "/out:$policy" (Join-Path $PSScriptRoot 'Policy.cs')
if($LASTEXITCODE){throw 'Policy compilation failed'}
$bridge=Join-Path $Out 'Messages.exe'
& $compiler @options /target:exe "/out:$bridge" "/reference:$policy" (Join-Path $PSScriptRoot 'Bridge.cs')
if($LASTEXITCODE){throw 'Controller interface compilation failed'}
$sim=@(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'sim') -File -Filter '*.cs' | Sort-Object Name | ForEach-Object {$_.FullName})
& $compiler @options /target:exe "/out:$exe" "/reference:$policy" @sim
if($LASTEXITCODE){throw 'Region compilation failed'}
Write-Output $exe
