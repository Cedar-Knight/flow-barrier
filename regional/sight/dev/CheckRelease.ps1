# Independent IL inspection of the public mod. It may read camera textures only
# in MedianView. Keep direct engine APIs, training labels and file access out
# of all local pressure, confidence and inter-site voting calculations.
[CmdletBinding()]
param(
    [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
    [string]$Dll,
    [switch]$Installed
)
$ErrorActionPreference='Stop'
if(!$Dll){$Dll=Join-Path $PSScriptRoot '..\..\..\build\regional\sight\Release\TidalSight.dll'}
$bin=(Get-Item -LiteralPath $Dll).FullName
[void][Reflection.Assembly]::LoadFrom((Join-Path $Game 'Mono\lib\mono\2.0\Mono.Cecil.dll'))
$asm=[Mono.Cecil.AssemblyFactory]::GetAssembly($bin)
if($asm.Name.Name -cne 'TidalSight' -or $asm.Name.Version.ToString() -ne '3.0.0.0'){throw 'Incorrect optical assembly'}
$methods=New-Object 'System.Collections.Generic.HashSet[string]'
$memberTypes=New-Object 'System.Collections.Generic.HashSet[string]'
$sites=New-Object 'System.Collections.Generic.HashSet[string]'
$calls=New-Object 'System.Collections.Generic.HashSet[string]'
$isolated=@('TidalSight.OpticalPolicy','TidalSight.CounterWindow','TidalSight.LocalDemand','TidalSight.Advice')
$valid=$isolated+@('System.ArgumentException','System.ArgumentOutOfRangeException','System.Array',
    'System.Double','System.Math','System.Object','System.Single')
function Read-TidalClass($part) {
    if($part.Name -match '^(FixedCounters|ExposureCheck|OracleCounters|Playback|MenuSmoke|Detectors)$'){
        throw "Development type $($part.Name)"
    }
    foreach($f in (@($part.Methods)+@($part.Constructors))){
        if(!$f){continue}
        [void]$methods.Add($f.Name)
        $location=$part.Name+'::'+$f.Name
        if(!$f.HasBody){continue}
        foreach($op in $f.Body.Instructions){
            if(!(($op.Operand -is [Mono.Cecil.MethodReference]) -or ($op.Operand -is [Mono.Cecil.FieldReference]))){continue}
            $v=$op.Operand
            $t=$v.DeclaringType.FullName
            [void]$calls.Add($v.ToString())
            if($part.FullName -in $isolated){
                [void]$memberTypes.Add($t)
                if($t -notin $valid){throw "Undeclared controller dependency $t"}
            }
            if($location -eq 'RoadRun::OpticalStep'){
                if($t -eq 'TidalSight.RoadRun' -and $v.Name -notin
                 'time','singleCamera','round','westIn','westOut','eastIn','eastOut','cancel','decisions','offers','sensor','policy','Stamp','Region'){
                    throw "Unreviewed controller data $v"
                }
                if($t -eq 'TidalSight.RoadRun/Test' -and $v.Name -notin 'current','close','delta','target'){
                    throw "Unreviewed actuator reading $v"
                }
                if($t -eq 'TidalSight.OpticalPipe' -and $v.Name -ne 'Totals'){throw 'Unexpected input to policy'}
                if($t -notin ($isolated+@('TidalSight.RoadRun','TidalSight.RoadRun/Test','TidalSight.Profile',
                     'TidalSight.OpticalPipe','System.String','System.IO.TextWriter'))){throw "External data at $location from $v"}
            }
            if($v.Name -in @('ReadPixels','GetRawTextureData')){
                if($location -ne 'MedianView::OnPostRender'){throw "Unexpected pixel reader $location"}
                [void]$sites.Add($v.Name)
            }
            if($t -eq 'System.Diagnostics.Process' -and $v.Name -eq 'Start'){
                if($location -ne 'OpticalPipe::Loop'){throw "Unexpected worker at $location"}
                [void]$sites.Add('Start')
            }
        }
    }
    foreach($inner in $part.NestedTypes){Read-TidalClass $inner}
}
foreach($type in $asm.MainModule.Types){Read-TidalClass $type}
$bad=@($methods|Where-Object {$_ -match '^(CheckPlayback|Capture|RecordGame|MenuSmoke|SaveLevel)$'})
$bad+=@($calls |Where-Object {$_ -match 'CaptureScreenshot|WebCamTexture|EncodeTo(PNG|JPG)|::Save(Game|Level|City)|System.Net\.'})
if($bad.Count){throw "Unwanted methods in release $bad"}
foreach($m in 'Reverse','PhysicalOccupancy','Pose','ConfirmPose','BuildSpine','CheckDirection','ReadCars',
 'WatchClock','DrawScreen','Viewfinder','EvaluateArray','OpticalStep','OnPostRender','Observe','Results','Totals'){
    if(!$methods.Contains($m)){throw "Missing method $m"}
}
foreach($t in $isolated){if(!$memberTypes.Contains($t)){throw "Missing local controller type $t"}}
if($sites.Count -ne 3 -or !$calls.Count){throw 'Missing optical reader or inference runtime'}
$sum=(Get-FileHash -LiteralPath $bin).Hash
if($Installed){
    $local=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Addons\Mods\TidalSight\TidalSight.dll'
    if($sum -ne (Get-FileHash -LiteralPath $local).Hash){throw 'Installed module differs'}
}
Write-Output "Checked $($methods.Count) method names, $($calls.Count) distinct members and $($memberTypes.Count) controller dependencies. SHA-256 $sum"
