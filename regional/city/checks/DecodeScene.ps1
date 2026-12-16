# Tests the decoder alone. Never creates a game window or a sound stream.
param([string]$Video='AB')
$ErrorActionPreference='Stop'
if($Video -notin @('AA','AB','Street')){throw 'Use a Tidal replay name.'}
$city=Split-Path $PSScriptRoot -Parent
$root=(Get-Item "$city\..\..").FullName
$movie="$root\output\Tidal-City-$Video.mp4"
$tool="$root\build\demo\encoder\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe"
$scratch="$root\build\regional\city\check-Scene"
[void](New-Item -ItemType Directory -Path $scratch -Force)
$bin="$scratch\Read.exe"
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:exe /optimize+ "/out:$bin" "$city\view\SceneReader.cs" "$PSScriptRoot\DecodeScene.cs"
if($LASTEXITCODE){throw 'Scene decoder compilation failed.'}
$frames=if($Video -eq 'Street'){
    $sha=(Get-FileHash -LiteralPath $movie).Hash
    $found=@(Get-ChildItem "$city\evidence\film\*\highlight.json" | ForEach-Object {
        $info=Get-Content $_.FullName -Raw|ConvertFrom-Json
        if($info.video_sha256 -eq $sha){$info}
    })
    if($found.Count -ne 1){throw 'No unique source.'}
    [int]$found[0].decoded
}elseif($Video -eq 'AB'){576}else{384}
if($Video -eq 'Street'){
    $index=& "$city\view\Stage.ps1" -Name $found[0].run -Root $root -Pair 'long04-shadow05'
    & $bin $tool $movie "$frames" "$($index.Rate)" "$($index.Chapters)"
}else{
    & $bin $tool $movie "$frames"
}
if($LASTEXITCODE){throw 'Scene decoder failed.'}
