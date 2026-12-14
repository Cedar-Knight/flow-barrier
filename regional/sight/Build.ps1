[CmdletBinding()]
param([ValidateSet('Release','Test','Reference')][string]$Mode='Release',
      [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
      [switch]$Install)
$ErrorActionPreference='Stop'
$base=(Get-Item -LiteralPath (Join-Path $PSScriptRoot '..\..')).FullName
$folder=Join-Path $base 'build\regional\sight'
$vis=Join-Path $base '.venv-tidal-vision\Scripts\python.exe'
& $vis -B (Join-Path $PSScriptRoot 'compose.py')
if($LASTEXITCODE){throw 'Incompatible show template.'}
$lib=Join-Path $Game 'Cities_Data\Managed'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$refs='mscorlib','System','System.Core','ICities','ColossalManaged','UnityEngine','Assembly-CSharp','Assembly-CSharp-firstpass' |
    ForEach-Object {'/reference:'+(Join-Path $lib "$_.dll")}
$out=Join-Path $folder $Mode
New-Item -ItemType Directory -Path $out -Force |Out-Null
$dll=Join-Path $out 'TidalSight.dll'
$src=Join-Path $PSScriptRoot 'src'
$local=@(Get-ChildItem -LiteralPath $src -Filter '*.cs' -File|Sort-Object Name|ForEach-Object FullName)
$generated=@(Get-ChildItem -LiteralPath (Join-Path $folder 'generated') -Filter '*.cs' -File|Sort-Object Name|ForEach-Object FullName)
$opts=@()
if($Mode -eq 'Test'){$opts+=@('/define:SHOW_TEST',(Join-Path $PSScriptRoot 'dev\Playback.cs'),(Join-Path $PSScriptRoot 'dev\ExposureCheck.cs'))}
if($Mode -eq 'Reference'){
    & $vis -B (Join-Path $PSScriptRoot 'dev\counts\make.py')
    if($LASTEXITCODE){throw 'Physical reference generation failed.'}
    $opts=@('/define:SHOW_TEST,COUNT_REFERENCE',(Join-Path $PSScriptRoot 'dev\Playback.cs'))
    $local=@()
    $generated=@(Get-ChildItem -LiteralPath (Join-Path $folder 'counter-source') -Filter '*.cs' -File|Sort-Object Name|ForEach-Object FullName)
}
& $compiler /nologo /target:library /noconfig /nostdlib /codepage:65001 /optimize+ "/out:$dll" $refs $local $generated $opts
if($LASTEXITCODE){throw 'Camera mod compilation failed.'}
$symbols=[Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($dll))
$ref=$Mode -eq 'Reference'
if(($symbols.Contains('FixedCounters') -ne $ref) -or ($symbols.Contains('OpticalPipe') -eq $ref) -or
   ($symbols.Contains('ExposureCheck') -ne ($Mode -eq 'Test'))){throw 'Reference and camera builds must stay disjoint.'}
$test=Join-Path $folder 'PolicyTests.exe'
& $compiler /nologo /target:exe /codepage:65001 /optimize+ "/out:$test" (Join-Path $src 'OpticalPolicy.cs') (Join-Path $PSScriptRoot 'dev\PolicyTests.cs')
if($LASTEXITCODE){throw 'Policy compilation failed.'}
& $test
if($LASTEXITCODE){throw 'Policy test failed.'}
Write-Output "$Mode $((Get-Item -LiteralPath $dll).Length) bytes $((Get-FileHash -LiteralPath $dll).Hash)"
& $compiler /nologo /target:exe /codepage:65001 /optimize+ "/out:$folder\Trace.exe" (Join-Path $src 'OpticalPolicy.cs') (Join-Path $PSScriptRoot 'dev\Trace.cs')
if($LASTEXITCODE){throw 'Standalone command replay compilation failed.'}
& $compiler /nologo /target:exe /noconfig /nostdlib /codepage:65001 /optimize+ "/out:$folder\Schedule.exe" "/reference:$lib\mscorlib.dll" (Join-Path $PSScriptRoot 'dev\Schedule.cs')
if($LASTEXITCODE){throw 'Independent release schedule compilation failed.'}
if($Install){& (Join-Path $PSScriptRoot 'Install.ps1') -Dll $dll}
