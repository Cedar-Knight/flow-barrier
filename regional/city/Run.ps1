[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]{1,40}$')][string]$Name,
    [ValidateSet('Base','Clock')][string]$Mode='Base',
    [ValidateSet('Graphics','Headless','Batch')][string]$Player='Graphics',
    [ValidateRange(1,3)][int]$Speed=3,
    [ValidateRange(512,32768)][int]$Frames=8192,
    [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
    [string]$Workshop='D:\steam\steamapps\workshop\content\255710\1637663252',
    [switch]$CompileOnly
)
$ErrorActionPreference='Stop'
if($Frames%8){throw 'Use a whole number of sample intervals.'}
$root=(Get-Item -LiteralPath "$PSScriptRoot\..\..").FullName
$base=Join-Path $root 'build\regional\city'
$bin=Join-Path $base 'bin'
$folder=Join-Path "$base\runs" $Name
$python=Join-Path $root '.venv-tidal-vision\Scripts\python.exe'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$managed=Join-Path $Game 'Cities_Data\Managed'
$api=Join-Path $Workshop 'TMPE.API.dll'
$scenario=Join-Path $Game 'Files\Scenarios\Fix the Traffic.crp'
$parent=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Addons\Mods'
$mod=Join-Path $parent 'TidalCity'
$copy=Join-Path $mod 'TidalCity.dll'
if(!$CompileOnly){
    if(Test-Path -LiteralPath $folder){throw 'New run label required.'}
    if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Another Cities session exists.'}
    if(!(Get-Process -Name steam -ErrorAction SilentlyContinue)){throw 'The Steam client must already be running.'}
    if(Test-Path -LiteralPath $mod){throw 'Review existing TidalCity folder.'}
}
New-Item -ItemType Directory -Path $bin -Force | Out-Null
& $python -B "$PSScriptRoot\compose.py"
if($LASTEXITCODE){throw 'Source composition failed.'}
$launcher=Join-Path $bin 'Desktop.exe'
$dll=Join-Path $bin 'TidalCity.dll'
$tool=@((Join-Path $PSScriptRoot 'Desktop.cs'),(Join-Path $PSScriptRoot 'Audio.cs'))
& $compiler /nologo /target:exe /optimize+ "/out:$launcher" $tool
if($LASTEXITCODE){throw 'Isolation build failed.'}
$refs='mscorlib','System','System.Core','ICities','UnityEngine','ColossalManaged','Assembly-CSharp','Assembly-CSharp-firstpass' |
    ForEach-Object {"/reference:$managed\$_.dll"}
$src=@(Get-ChildItem -LiteralPath "$base\generated","$PSScriptRoot\src" -Filter '*.cs' -File | Sort-Object FullName | ForEach-Object FullName)
& $compiler /nologo /target:library /noconfig /nostdlib /optimize+ /codepage:65001 "/out:$dll" $refs "/reference:$api" $src
if($LASTEXITCODE){throw 'Lab build failed.'}
if($CompileOnly){Write-Output 'City lab built.';return}
function Get-CitySaveState {
    $saves=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Saves'
    if(Test-Path -LiteralPath $saves){
        Get-ChildItem -LiteralPath $saves -Filter '*.crp' -File | Sort-Object Name |
            ForEach-Object { $_.Name+':'+$_.Length+':'+$_.LastWriteTimeUtc.Ticks }
    }
}
$original=@(Get-CitySaveState)
New-Item -ItemType Directory -Path $folder | Out-Null
Set-Content -LiteralPath "$folder\survey.txt" -Value @('Fix the Traffic',"$Frames") -Encoding ascii
Set-Content -LiteralPath "$folder\lab.txt" -Value @($Mode,"$Speed",$Player) -Encoding ascii
(@($dll,$launcher,$scenario,$api,"$managed\Assembly-CSharp.dll","$managed\UnityEngine.dll",$PSCommandPath,"$PSScriptRoot\compose.py")+$tool+$src) | ForEach-Object {
    [pscustomobject]@{name=(Split-Path -Leaf $_);sha256=(Get-FileHash -LiteralPath $_).Hash}
} | Export-Csv -LiteralPath "$folder\versions.csv" -Encoding ascii
$hash=(Get-FileHash -LiteralPath $dll).Hash
$prior=@($env:TIDAL_CITY,$env:SteamAppId,$env:SteamGameId)
New-Item -ItemType Directory -Path $mod | Out-Null
try{
    Copy-Item -LiteralPath $dll -Destination $copy
    if((Get-FileHash -LiteralPath $copy).Hash -ne $hash){throw 'Installation mismatch.'}
    $env:TIDAL_CITY=$folder
    $env:SteamAppId=$env:SteamGameId='255710'
    Write-Output "City Lab $Name $Mode $Player frames=$Frames"
    & $launcher $Game $Player
    $status=$LASTEXITCODE
    if((@(Get-CitySaveState) -join '|') -cne ($original -join '|')){throw 'Player save metadata changed. Review.'}
    Set-Content -LiteralPath "$folder\save-check.txt" -Encoding ascii -Value 'unchanged'
    if($status){throw "Player exit $status in $folder"}
    $log=Get-Content -LiteralPath "$folder\survey.log" -Encoding utf8 -Raw
    if(!$log.Contains("COMPLETE tick=$Frames ") -or $log.Contains('ERROR') -or !$log.Contains('Exit dedicated survey')){
        throw "Incomplete lab in $folder"
    }
    Write-Output "Complete $folder"
}finally{
    $env:TIDAL_CITY,$env:SteamAppId,$env:SteamGameId=$prior
    if(!(Get-Process -Name Cities -ErrorAction SilentlyContinue)){
        $item=Get-Item -LiteralPath $mod
        $contents=@(Get-ChildItem -LiteralPath $mod -Force)
        if($item.Parent.FullName -eq $parent -and !$item.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -and
           $contents.Count -eq 1 -and $contents[0].FullName -eq $copy -and
           !$contents[0].Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -and (Get-FileHash -LiteralPath $copy).Hash -eq $hash){
            Remove-Item -LiteralPath $copy
            if(@(Get-ChildItem -LiteralPath $mod -Force).Count -eq 0){Remove-Item -LiteralPath $mod}
        }
    }
}
