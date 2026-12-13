param([Parameter(Mandatory)][ValidatePattern('^[a-z0-9_-]{1,32}$')][string]$Run,
      [ValidateSet('census','probe','trial')][string]$Mode='census',
      [int]$Seed=1,
      [string]$InputPlan,
      [string]$Game='D:\steam\steamapps\common\Cities_Skylines')
$ErrorActionPreference='Stop'
if (Get-Process -Name Cities -ErrorAction SilentlyContinue) {throw 'An existing Cities session must be left alone.'}
$managed = Join-Path $Game 'Cities_Data\Managed'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$folder = Join-Path $root "build\study\$Run"
if (Test-Path -LiteralPath $folder) {throw 'Use a new run name.'}
if ($Seed -ge 101 -and (!$InputPlan -or !(Test-Path -LiteralPath $InputPlan -PathType Leaf))) {
    throw 'A prepared request file is needed for transfer or spacing trials.'
}
$mods = Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Addons\Mods\TidalStudy'
$references = 'mscorlib','System','System.Core','ICities','UnityEngine','ColossalManaged','Assembly-CSharp','Assembly-CSharp-firstpass' |
    ForEach-Object { "/reference:$managed\$_.dll" }
$dll = Join-Path $root 'build\study\TidalStudy.dll'
New-Item -ItemType Directory -Force -Path (Split-Path $dll -Parent) | Out-Null
$src = Get-ChildItem -LiteralPath $PSScriptRoot -Filter '*.cs' -File | Select-Object -ExpandProperty FullName
& $compiler /nologo /target:library /noconfig /nostdlib /optimize+ /out:$dll $references $src
if ($LASTEXITCODE -ne 0) {throw 'Build failed'}
if (Test-Path -LiteralPath $mods) {
    if (!(Test-Path -LiteralPath (Join-Path $mods 'tidal-local.txt'))) {throw 'Unknown existing mod folder'}
} else {
    New-Item -ItemType Directory -Path $mods | Out-Null
    Set-Content -LiteralPath (Join-Path $mods 'tidal-local.txt') -Value 'Tidal study runner' -Encoding ascii
}
Copy-Item -LiteralPath $dll -Destination (Join-Path $mods 'TidalStudy.dll')
New-Item -ItemType Directory -Path $folder | Out-Null
if ($Seed -ge 101) {Copy-Item -LiteralPath $InputPlan -Destination (Join-Path $folder 'requests.csv')}
Set-Content -LiteralPath (Join-Path $folder 'armed.txt') -Value @($Mode,"$Seed") -Encoding ascii
$arguments = '-screen-fullscreen 0 -screen-width 960 -screen-height 540 -logFile "' + $folder + '\player.log"'
if (!(Get-Process -Name steam -ErrorAction SilentlyContinue)) {throw 'Use the running Steam client for this installed game.'}
$proc=Start-Process -FilePath (Join-Path $Game 'Cities.exe') -WorkingDirectory $Game -WindowStyle Hidden -PassThru -ArgumentList $arguments -Environment @{TIDAL_STUDY_OUTPUT=$folder; SteamAppId='255710'; SteamGameId='255710'}
Write-Output "Run $Run, PID $($proc.Id). Read run.txt in $folder. Create stop.txt there for an early exit."
