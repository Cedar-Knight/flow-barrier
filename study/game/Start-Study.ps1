param([Parameter(Mandatory)][ValidatePattern('^[a-z0-9_-]{1,32}$')][string]$Run,
      [ValidateSet('census','watch','probe','trial')][string]$Mode='census',
      [int]$Seed=1,
      [string]$InputPlan,
      [string]$Game='D:\steam\steamapps\common\Cities_Skylines')
$ErrorActionPreference='Stop'
if (Get-Process -Name Cities -ErrorAction SilentlyContinue) {throw 'An existing Cities session must be left alone.'}
if (!(Get-Process -Name steam -ErrorAction SilentlyContinue)) {throw 'Use the running Steam client for this installed game.'}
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
if (Test-Path -LiteralPath $mods) {
    $existing = Get-Item -LiteralPath $mods
    $marker = Join-Path $mods 'tidal-local.txt'
    $installed = Join-Path $mods 'TidalStudy.dll'
    $files = @(Get-ChildItem -LiteralPath $mods -Force)
    if ($existing.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -or
        $files.Count -ne 2 -or @($files | Where-Object { $_.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) }).Count -or
        (Get-Content -LiteralPath $marker -Raw).Trim() -ne 'Tidal study runner' -or
        (Get-FileHash -LiteralPath $installed).Hash -ne (Get-FileHash -LiteralPath $dll).Hash) {
        throw 'An existing mod folder needs review.'
    }
}
New-Item -ItemType Directory -Force -Path (Split-Path $dll -Parent) | Out-Null
$src = Get-ChildItem -LiteralPath $PSScriptRoot -Filter '*.cs' -File | Select-Object -ExpandProperty FullName
if ($Seed -ge 200) {
    if ($Mode -ne 'trial') {throw 'Connected roads require trial mode'}
    $src += '/define:TIDAL_MERGE'
    $src += (Join-Path $PSScriptRoot 'connected\Merge.cs')
    $src += (Join-Path $PSScriptRoot 'connected\Signals.cs')
}
& $compiler /nologo /target:library /noconfig /nostdlib /optimize+ /out:$dll $references $src
if ($LASTEXITCODE -ne 0) {throw 'Build failed'}
if (!(Test-Path -LiteralPath $mods)) {
    New-Item -ItemType Directory -Path $mods | Out-Null
    Set-Content -LiteralPath (Join-Path $mods 'tidal-local.txt') -Value 'Tidal study runner' -Encoding ascii
}
Copy-Item -LiteralPath $dll -Destination (Join-Path $mods 'TidalStudy.dll')
New-Item -ItemType Directory -Path $folder | Out-Null
if ($Seed -ge 101) {Copy-Item -LiteralPath $InputPlan -Destination (Join-Path $folder 'requests.csv')}
Set-Content -LiteralPath (Join-Path $folder 'armed.txt') -Value @($Mode,"$Seed") -Encoding ascii
$arguments = '-screen-fullscreen 0 -screen-width 960 -screen-height 540 -logFile "' + $folder + '\player.log"'
$proc=Start-Process -FilePath (Join-Path $Game 'Cities.exe') -WorkingDirectory $Game -WindowStyle Hidden -PassThru -ArgumentList $arguments -Environment @{TIDAL_STUDY_OUTPUT=$folder; SteamAppId='255710'; SteamGameId='255710'}
Write-Output "Run $Run, PID $($proc.Id). Read run.txt in $folder. Create stop.txt there for an early exit."
