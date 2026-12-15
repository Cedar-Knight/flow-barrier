# A quiet entry point for historical experiments whose original bytes are
# bound to published protocols. Only change the launch and exit checks in
# memory. Do not write over the original, its test design or a previous run.
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('Study','Probe','Barrier','Capture','Sight','Bridge','Confirm','Curb')]
    [string]$Profile,
    [hashtable]$Options=@{},
    [switch]$Check
)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$plans=@{
    Study=@('study/game/Start-Study.ps1','DD9B48FE28F3CBD038C820B7C7F586376AFAB3955BD3AD3DE1242860CE5BA229')
    Probe=@('regional/probe/Invoke-Probe.ps1','030130B1162517D3C5C2B4006F9B6302340C56422BCD07D68BD218A48365FC47')
    Barrier=@('regional/show/dev/Exercise.ps1','1CE86C8597A2BA23230D424A2B14B556A6159FC44FAD5F8405E57A1A4FD477F6')
    Capture=@('regional/vision/capture.ps1','E0A4435F6D16FC5448718E920F372321CAE659ADF5073EB420500A240D923275')
    Sight=@('regional/sight/dev/Exercise.ps1','86439DE2832CF7B8DD79C007B58DF5B1806F24D885664EF441F8E2284E602AF3')
}
foreach($task in 'bridge','confirm','curb'){
    $plans[$task]=@("build/regional/$task/probe/capture.ps1",'43CDF4EA7AABD2831A4839A5E849FC2BB967669FE204F8E93614A0DD39DB3490')
}
$relative,$digest=$plans[$Profile]
$src=Join-Path $root $relative
$TidalTrialSource=Split-Path -Parent $src
$TidalTrialGuard=Join-Path $PSScriptRoot 'Start-DevGuard.ps1'
$bytes=[IO.File]::ReadAllBytes($src)
$hasher=[Security.Cryptography.SHA256]::Create()
try{
    $actual=[BitConverter]::ToString($hasher.ComputeHash($bytes)).Replace('-','')
    if($actual -cne $digest){throw "Historical source has changed. Review its launch path before starting $Profile."}
    $source=[Text.Encoding]::UTF8.GetString($bytes).TrimStart([char]0xfeff)
    $source=$source.Replace('$PSScriptRoot','$TidalTrialSource')
    $lines=$source.Split([char]10)
    $calls=@(for($i=0;$i -lt $lines.Length;$i++){if($lines[$i].Contains('$proc=Start-Process ')){$i}})
    if($calls.Count -ne 1){throw 'Expected one original launch.'}
    $j=$calls[0]
    $line=$lines[$j].TrimEnd()
    if(!$line.Contains("'Cities.exe'") -or !$line.Contains('-WindowStyle Hidden') -or !$line.Contains(' -Environment ')){
        throw 'Historical launch not recognised.'
    }
    $envArgs=($line -split ' -Environment ',2)[1]
    $indent=([regex]::Match($line,'^\s+')).Value
    $size=if($Profile -in 'Barrier','Sight'){' -Width $Width -Height $Height'}else{''}
    if(!$lines[$j-1].Contains('-screen-fullscreen 0')){throw 'Player options changed.'}
    $lines[$j-1]=''
    $lines[$j]=$indent+'$proc=& $TidalTrialGuard -Game $Game -Variables '+$envArgs+$size
    $lines[$j+1]=$lines[$j+1].Replace('PID $(','guard PID $(')
    if($Profile -ne 'Study'){
        $audit=@(for($i=$j+2;$i -lt $lines.Length;$i++){
            if($lines[$i] -match '^\s*\$(?:log|run)=Get-Content '){$i}
        })
        if($audit.Count -ne 1){throw 'Expected one completion audit.'}
        $k=$audit[0]
        $lines[$k]=$indent+'if($proc.ExitCode -ne 0){throw "Audio or desktop check failed. Review $folder\quiet.log."}'+[Environment]::NewLine+$lines[$k]
    }
    $source=$lines -join [char]10
    $tokens=$null
    $issues=$null
    $ast=[Management.Automation.Language.Parser]::ParseInput($source,[ref]$tokens,[ref]$issues)
    if($issues.Count -or $source.Contains('Start-Process') -or $source.Contains('$PSScriptRoot') -or
       [regex]::Matches($source,'\$proc=& \$TidalTrialGuard ').Count -ne 1){throw 'Guarded launch validation failed.'}
    $script=$ast.GetScriptBlock()
    $generated=[BitConverter]::ToString($hasher.ComputeHash([Text.Encoding]::UTF8.GetBytes($source))).Replace('-','')
}finally{$hasher.Dispose()}
if($Check){
    [pscustomobject]@{Profile=$Profile;Source=$relative;Original=$actual;Guarded=$generated;CheckOnly=$true}
    return
}
if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Leave the current game alone.'}
function Get-TidalDevelopmentSave {
    $folder=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Saves'
    if(Test-Path -LiteralPath $folder){
        Get-ChildItem -LiteralPath $folder -Filter '*.crp' -File | Sort-Object Name |
            ForEach-Object { $_.Name+':'+$_.Length+':'+$_.LastWriteTimeUtc.Ticks }
    }
}
$before=@(Get-TidalDevelopmentSave) -join '|'
Write-Host "Guarded development run $Profile original $actual adapted $generated"
& $script @Options
if($Profile -ne 'Study' -and !$Options.CompileOnly){
    if((@(Get-TidalDevelopmentSave) -join '|') -cne $before){throw 'Local save metadata changed.'}
    if($Profile -eq 'Probe'){
        $at=Join-Path $root ('build/regional/'+$Options.Run)
        if(!(Test-Path -LiteralPath "$at/quiet.log")){throw 'Missing guarded probe log.'}
        Set-Content -LiteralPath "$at/save-check.txt" -Encoding ascii -Value unchanged
    }
    Write-Host 'Save metadata unchanged.'
}
