param([ValidateRange(1,5)][int]$First=1, [ValidateRange(1,5)][int]$Last=5,
      [ValidatePattern('^[a-z0-9_-]{1,25}$')][string]$Prefix='main',
      [string]$Game='D:\steam\steamapps\common\Cities_Skylines')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
if ($Last -lt $First) {throw 'Incorrect batch range'}
foreach ($batch in $First..$Last) {
    $name = "$Prefix$batch"
    $dest = Join-Path $root "build\study\$name"
    $status = & (Join-Path $PSScriptRoot 'Start-Study.ps1') -Run $name -Mode trial -Seed $batch -Game $Game
    Write-Output $status
    if ($status -notmatch 'PID (\d+)\.') {throw 'Unknown launch state'}
    $jobId = [int]$Matches[1]
    Wait-Process -Id $jobId -Timeout 720
    $log = Get-Content -LiteralPath "$dest\run.txt" -Raw
    if ($log -match 'FAILED|Stopped' -or $log -notmatch 'COMPLETE trial frame \d+ checked trips 13312') {
        throw "Review incomplete run $name before continuing"
    }
    $player = (Get-Content -LiteralPath "$dest\player.log" -Raw) -split 'Waiting for simulation to quit'
    if ($player[0] -match 'Path find error') {throw "Path error during $name"}
    if ((Get-Content -LiteralPath "$dest\trips.csv").Count -ne 13313) {throw 'Trip count mismatch'}
    Write-Output "Completed $name"
}
