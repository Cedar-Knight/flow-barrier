# Read just the viewport constants used by the installed CameraController.
# The first optical test predates logging the actual viewport on every frame.
[CmdletBinding()]
param([string]$Game='D:\steam\steamapps\common\Cities_Skylines')
$ErrorActionPreference='Stop'
$city=Split-Path $PSScriptRoot -Parent
$root=(Get-Item "$city\..\..").FullName
$folder=Join-Path $root 'build\regional\city\runs\railF1'
$dll=Join-Path $Game 'Cities_Data\Managed\Assembly-CSharp.dll'
$versions=@{}
foreach($f in (Import-Csv -LiteralPath "$folder\versions.csv")){$versions[$f.name]=$f.sha256.ToLowerInvariant()}
if($versions['Assembly-CSharp.dll'] -ne (Get-FileHash -LiteralPath $dll).Hash -or
   $versions['Recorder.cs'] -ne '52674E0A8BEB163E180BEE28B04F622C5F9B3E29E9302B141C44209929DEF57D' -or
   $versions['Follow.cs'] -ne '125CB1867F1095F66C0F85E685C8F410B68DB810795426ACC5199830F9DA9001'){
    throw 'Only the original railF1 recorder needs the menu rectangle.'
}
[void][Reflection.Assembly]::LoadFrom((Join-Path $Game 'Mono\lib\mono\2.0\Mono.Cecil.dll'))
$a=[Mono.Cecil.AssemblyFactory]::GetAssembly($dll)
$t=$a.MainModule.Types | Where-Object {$_.FullName -ceq 'CameraController'}
$m=$t.Methods | Where-Object {$_.Name -ceq 'UpdateFreeCamera'}
$k=$t.Constructors | Where-Object {$_.Name -ceq '.cctor'}
$name='kFullScreenWithoutMenuBarRect'
if(@($m.Body.Instructions | Where-Object {$_.OpCode.Name -eq 'ldsfld' -and $_.Operand.Name -ceq $name}).Count -ne 1){
    throw 'Cannot identify the ordinary game viewport.'
}
$ops=@($k.Body.Instructions)
$values=@()
for($i=5;$i -lt $ops.Count;$i++){
    if($ops[$i].OpCode.Name -cne 'stsfld' -or $ops[$i].Operand.Name -cne $name){continue}
    if($ops[$i-1].OpCode.Name -cne 'newobj' -or $ops[$i-1].Operand.DeclaringType.FullName -cne 'UnityEngine.Rect'){throw 'Constructor mismatch'}
    for($j=$i-5;$j -lt $i-1;$j++){
        if($ops[$j].OpCode.Name -cne 'ldc.r4'){throw 'Not a viewport constant'}
        $values+=[Math]::Round([double]$ops[$j].Operand,6)
    }
}
if($values.Count -ne 4){throw 'Ambiguous menu rectangle'}
$result=[ordered]@{
    run='railF1'
    host=$versions['Assembly-CSharp.dll']
    recorder=$versions['Recorder.cs']
    follow=$versions['Follow.cs']
    field='CameraController.'+$name
    rectangle=$values
}
$dest=Join-Path $city 'evidence\film\railF1'
New-Item -ItemType Directory -Path $dest -Force|Out-Null
$json=(ConvertTo-Json -InputObject $result).Replace("`r`n","`n")+"`n"
[IO.File]::WriteAllText((Join-Path $dest 'viewport.json'),$json,(New-Object System.Text.UTF8Encoding($false)))
Write-Output $json
