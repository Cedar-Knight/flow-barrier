# Compare two compilations. This check never starts Cities or modifies the mixer.
[CmdletBinding()]
param([string]$Game='D:\steam\steamapps\common\Cities_Skylines')
$ErrorActionPreference='Stop'
$city=Split-Path $PSScriptRoot -Parent
$root=(Get-Item "$city\..\..").FullName
$path=Join-Path $root 'build\regional\city\check-View\TidalCity.dll'
$launcher=Join-Path $city 'Run.ps1'
[void][Reflection.Assembly]::LoadFrom((Join-Path $Game 'Mono\lib\mono\2.0\Mono.Cecil.dll'))
function Measure-CityMixerCalls {
    param([string]$File,[string]$Variant)
    $a=[Mono.Cecil.AssemblyFactory]::GetAssembly($File)
    $calls=0
    $methods=0
    $setters=@()
    foreach($t in $a.MainModule.Types){
        foreach($m in $t.Methods){
            if(!$m.HasBody){continue}
            $methods++
            foreach($i in $m.Body.Instructions){
                if($i.Operand -isnot [Mono.Cecil.MethodReference]){continue}
                $calls++
                $signature=$i.Operand.ToString()
                if($signature -match '::SetMasterVolume|::SetMute\('){throw "Unexpected external audio call in $Variant"}
                if($signature -match 'AudioListener::set_|AudioManager::set_Mute'){
                    $setters+=$signature
                }
            }
        }
    }
    if($calls -lt 50 -or $methods -lt 25){throw 'No inspectable mod'}
    [pscustomobject][ordered]@{
        variant=$Variant
        methods=$methods
        references=$calls
        setters=@($setters|Sort-Object)
    }
}
$observed=@()
foreach($style in 'Rehearsal','Watch'){
    & $launcher -Game $Game -Name replay-inspect -Mode View -Player Graphics -Site 3 -Frames 512 -Capture $style -CompileOnly | Out-Null
    $result=Measure-CityMixerCalls -File $path -Variant $style
    if($style -eq 'Rehearsal'){
        $expected=@('AudioManager::set_MuteAll','AudioManager::set_MuteRadio','UnityEngine.AudioListener::set_pause','UnityEngine.AudioListener::set_volume')
        foreach($e in $expected){
            if(@($result.setters|Where-Object { $_.Contains($e+'(') }).Count -ne 1){throw "Missing background mixer guard $e"}
        }
        if($result.setters.Count -ne 4){throw 'Unexpected background mixer call'}
    }elseif($result.setters.Count -ne 0){throw 'Mute code in manual playback'}
    $observed+=$result
}
$out=Join-Path $city 'evidence\quiet'
New-Item -ItemType Directory -Force -Path $out|Out-Null
$json=ConvertTo-Json -InputObject $observed -Depth 4
[IO.File]::WriteAllText((Join-Path $out 'audio-scope.json'),$json.Replace("`r`n","`n")+"`n",(New-Object System.Text.UTF8Encoding($false)))
$observed|Select-Object variant,methods,references,@{Name='AudioSetterCalls';Expression={$_.setters.Count}}
