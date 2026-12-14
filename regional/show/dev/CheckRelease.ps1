[CmdletBinding()]
param([string]$Game='D:\steam\steamapps\common\Cities_Skylines',
      [string]$Dll,
      [switch]$Installed)
$ErrorActionPreference='Stop'
if (!$Dll) {$Dll=Join-Path $PSScriptRoot '..\..\..\build\regional\show\Release\TidalBarrier.dll'}
$binary=(Get-Item -LiteralPath $Dll).FullName
[void][Reflection.Assembly]::LoadFrom((Join-Path $Game 'Mono\lib\mono\2.0\Mono.Cecil.dll'))
$assembly=[Mono.Cecil.AssemblyFactory]::GetAssembly($binary)
if($assembly.Name.Name -ne 'TidalBarrier' -or $assembly.Name.Version.ToString() -ne '2.0.0.0'){
    throw 'Not the versioned TidalBarrier assembly.'
}
$methods=New-Object 'System.Collections.Generic.HashSet[string]'
$callList=New-Object 'System.Collections.Generic.HashSet[string]'
function Inspect-DemoType($type) {
    foreach($m in (@($type.Methods)+@($type.Constructors))){
        if(!$m){continue}
        [void]$methods.Add($m.Name)
        if($m.HasBody){
            foreach($inst in $m.Body.Instructions){
                if($inst.Operand -is [Mono.Cecil.MethodReference]){
                    [void]$callList.Add($inst.Operand.ToString())
                }
            }
        }
    }
    foreach($child in $type.NestedTypes){Inspect-DemoType $child}
}
foreach($part in $assembly.MainModule.Types){Inspect-DemoType $part}
$bad=@($methods | Where-Object {$_ -match '^(CheckPlayback|Capture|RecordGame|MenuSmoke)$'})
$bad+=@($callList | Where-Object {$_ -match 'ReadPixels|CaptureScreenshot|WebCamTexture|EncodeTo(PNG|JPG)|GetRawTextureData|::SaveGame|::SaveLevel|::SaveCity'})
if($bad.Count){throw "Unexpected test, image readback or save methods: $bad"}
foreach($name in 'OnSettingsUI','Reverse','PhysicalOccupancy','Pose','ConfirmPose','BuildSpine','Observe','CheckDirection','ReadCars','WatchClock','DrawScreen','Machine','Results'){
    if(!$methods.Contains($name)){throw "Missing method $name"}
}
if(!$callList.Count){throw 'No call references read'}
$sum=(Get-FileHash -LiteralPath $binary).Hash
if($Installed){
    $installedFile=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Addons\Mods\TidalBarrier\TidalBarrier.dll'
    if($sum -ne (Get-FileHash -LiteralPath $installedFile).Hash){throw 'Installed module differs.'}
}
Write-Output "Release verified. $($methods.Count) method names, $($callList.Count) distinct calls. SHA-256 $sum"
