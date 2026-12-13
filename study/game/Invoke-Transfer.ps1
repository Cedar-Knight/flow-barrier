param([ValidateSet('profile1','profile2','profile3','gap12','gap27','native1','length1','short1','short2','short3','short4','short5')][string[]]$Names =
      @('profile1','profile2','profile3','gap12','gap27'),
      [string]$Plans='build\study\plans',
      [string]$Game='D:\steam\steamapps\common\Cities_Skylines')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$indices = @{profile1=101;profile2=102;profile3=103;gap12=104;gap27=105}
$indices['native1']=106
$indices['length1']=111
foreach ($i in 1..5) {$indices["short$i"] = 120+$i}
foreach ($name in $Names) {
    $inputFile = (Resolve-Path (Join-Path $Plans "$name.csv")).Path
    $n = (Get-Content -LiteralPath $inputFile).Count - 1
    if ($n -lt 1) {throw "Empty replay $name"}
    $status = & (Join-Path $PSScriptRoot 'Start-Study.ps1') -Run $name -Mode trial -Seed $indices[$name] -InputPlan $inputFile -Game $Game
    Write-Output $status
    if ($status -notmatch 'PID (\d+)\.') {throw 'Unknown launch state'}
    $jobId = [int]$Matches[1]
    Wait-Process -Id $jobId -Timeout 720
    $dest = Join-Path $root "build\study\$name"
    $log = Get-Content -LiteralPath "$dest\run.txt" -Raw
    if ($log -match 'FAILED|Stopped' -or $log -notmatch "COMPLETE trial frame \d+ checked trips $n\b") {
        throw "Review incomplete run $name"
    }
    $player = (Get-Content -LiteralPath "$dest\player.log" -Raw) -split 'Waiting for simulation to quit'
    if ($player[0] -match 'Path find error') {throw "Path error during $name"}
    if ((Get-Content -LiteralPath "$dest\trips.csv").Count -ne (1+$n)) {throw 'Trip count mismatch'}
    if ($indices[$name] -ge 106) {
        $gaps = @(Import-Csv -LiteralPath "$dest\spacing.csv")
        if ($gaps.Count -ne 72 -or @($gaps | Where-Object {[int]$_.overlap_frames -gt 0}).Count) {
            throw "Review physical spacing for $name"
        }
    }
    Write-Output "Completed $name"
}
