# Run the new unsaved two-merge test. Each launch is isolated from player saves.
param([ValidateSet('probe','merge1','merge2','merge3','merge4','merge5')]
      [string[]]$Names=@('merge1','merge2','merge3','merge4','merge5'),
      [string]$Plans='build\study\merge-plans',
      [string]$Game='D:\steam\steamapps\common\Cities_Skylines')
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
foreach ($name in $Names) {
    $file=(Resolve-Path -LiteralPath (Join-Path $Plans "$name.csv")).Path
    $n=(Get-Content -LiteralPath $file).Count-1
    if ($n -ne $(if ($name -eq 'probe'){2412}else{9648})) {throw 'Input incomplete'}
    $b=if($name -eq 'probe'){200}else{200+[int]$name.Substring(5)}
    $status=& (Join-Path $PSScriptRoot 'Start-Study.ps1') -Run $name -Mode trial -Seed $b -InputPlan $file -Game $Game
    Write-Output $status
    if ($status -notmatch 'PID (\d+)\.') {throw 'Unknown launch state'}
    Wait-Process -Id ([int]$Matches[1]) -Timeout 720
    $dest=Join-Path $root "build\study\$name"
    $log=Get-Content -LiteralPath "$dest\run.txt" -Raw
    if ($log -match 'FAILED|Stopped' -or $log -notmatch "COMPLETE merge frame \d+ checked trips $n\b") {
        throw "Review incomplete run $name"
    }
    $player=(Get-Content -LiteralPath "$dest\player.log" -Raw) -split 'Waiting for simulation to quit'
    if ($player[0] -match 'Path find error|Simulation error' -or $player[-1] -notmatch 'Simulation terminated') {
        throw "Check runtime in $name"
    }
    if ((Get-Content -LiteralPath "$dest\trips.csv").Count -ne (1+$n)) {throw 'Trip count mismatch'}
    $measurements=@(Import-Csv -LiteralPath "$dest\spacing.csv")
    if ($measurements.Count -ne $(if($name -eq 'probe'){12}else{48}) -or
        @($measurements|Where-Object {[long]$_.overlap_frames -gt 0}).Count) {throw "Check spacing in $name"}
    Write-Output "Completed $name"
}
