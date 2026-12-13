# Run the new unsaved two-merge test. Each launch is isolated from player saves.
param([ValidateSet('probe','merge1','merge2','merge3','merge4','merge5',
                   'lamp','lights1','lights2','lights3','lights4','lights5',
                   'load1','load2','load3','load4','load5')]
      [string[]]$Names,
      [string]$Plans,
      [switch]$Lights,
      [string]$Game='D:\steam\steamapps\common\Cities_Skylines')
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
if (!$Names) {
    if ($Lights) {$Names=@('lights1','lights2','lights3','lights4','lights5')}
    else {$Names=@('merge1','merge2','merge3','merge4','merge5')}
}
if (!$Plans) {
    if ($Lights) {$Plans='build\study\light-plans'}
    else {$Plans='build\study\merge-plans'}
}
foreach ($name in $Names) {
    if ($Lights.IsPresent -ne ($name -match '^(lamp|lights[1-5]|load[1-5])$')) {throw 'Check the lights switch'}
    $file=(Resolve-Path -LiteralPath (Join-Path $Plans "$name.csv")).Path
    $n=(Get-Content -LiteralPath $file).Count-1
    $probe=$name -in @('probe','lamp')
    $size=if($Lights){3888}else{2412}
    if ($n -ne $(if ($probe){$size}else{4*$size})) {throw 'Input incomplete'}
    $b=if($name -match '^load'){400}elseif($Lights){300}else{200}
    if (!$probe) {$b+=[int]$name.Substring($name.Length-1)}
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
    if ($measurements.Count -ne $(if($probe){12}else{48}) -or
        @($measurements|Where-Object {[long]$_.overlap_frames -gt 0}).Count) {throw "Check spacing in $name"}
    if ($Lights) {
        $signals=@(Import-Csv -LiteralPath "$dest\signals.csv")
        if ($signals.Count -ne $measurements.Count -or
            @($signals|Where-Object {[int]$_.lost_flag -gt 0}).Count) {throw "Check signals in $name"}
    }
    Write-Output "Completed $name"
}
