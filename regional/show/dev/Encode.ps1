[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Run,
      [string]$Encoder='ffmpeg.exe',
      [string]$Target)
$ErrorActionPreference='Stop'
if (!$Target) {$Target=Join-Path $PSScriptRoot '..\..\..\output\Tidal-Regional-Chapter.mp4'}
if(Test-Path -LiteralPath $Target){throw 'Use a new destination for each video.'}
$log=Get-Content -LiteralPath (Join-Path $Run 'session.log') -Raw
if($log -notmatch 'RECORD (\d+x\d+) frames=(\d+) unique=(\d+) fps=(\d+)'){throw 'Recording did not finish.'}
$size=$Matches[1]
$count=[int]$Matches[2]
$fresh=[int]$Matches[3]
$fps=[int]$Matches[4]
$w,$h=$size.Split('x')
$raw=Get-Item -LiteralPath (Join-Path $Run 'frames.rgb')
$frames=@(Import-Csv -LiteralPath (Join-Path $Run 'frames.csv'))
if($frames.Count -ne $count -or $raw.Length -ne [long]$w*[long]$h*3*$count){throw 'Incomplete recording'}
if($log -match 'ERROR|TEST TIMEOUT' -or !$log.Contains('COMPLETE round=1')){throw 'Game did not complete'}
$names=@('Title','Matched roads','Closing the lane','Moving the barrier','Verifying direction','Three lanes inbound',
    'Closing the borrowed lane','Returning the barrier','Verifying restoration','Two lanes each way','Results')
$expected='Title Open Drain Transfer Check Open Drain Transfer Check Open Complete'
if($log.Contains('COMPLETE round=2') -and $log.Contains('START round=2 profile=Evening')){
    $expected+=' Open Drain Transfer Check Open Drain Transfer Check Open Complete'
    $names=@('Title','AM matched roads','AM closing','AM moving the barrier','AM verifying direction',
        'AM three lanes inbound','AM closing the borrowed lane','AM returning the barrier','AM verifying restoration',
        'AM two lanes each way','AM results','PM matched roads','PM closing','PM moving the barrier',
        'PM verifying direction','PM three lanes outbound','PM closing the borrowed lane','PM returning the barrier',
        'PM verifying restoration','PM two lanes each way','PM results')
}
if($log.Contains('START round=1 profile=Evening')){$names[5]='Three lanes outbound'}
if($fresh -ne $count -or $fps -ne 30){throw 'Every frame must be individually rendered at 30 fps.'}
$sequence=@()
$starts=@()
$last=''
for($i=0;$i -lt $frames.Count;$i++){
    $row=$frames[$i]
    if([int]$row.frame -ne $i){throw 'Frame index mismatch'}
    if($row.step -eq 'Setup' -and $last -eq 'Title'){continue}
    if($row.step -ne $last) {
        $starts+=$i
        $sequence+=$row.step
        $last=$row.step
    }
}
if(($sequence -join ' ') -ne $expected){throw "Unexpected order $sequence"}
# Only extend the static results screen so it remains readable.
$hold=[Math]::Max(0,6*$fps-($count-$starts[-1]))
$starts+=($count+$hold)
$meta=Join-Path $Run 'chapters.ffmeta'
$lines=@(';FFMETADATA1','title=Tidal 2 | Articulated barrier','artist=Tidal')
for($i=0;$i -lt $names.Count;$i++){
    $lines+=@('[CHAPTER]',"TIMEBASE=1/$fps","START=$($starts[$i])","END=$($starts[$i+1])","title=$($names[$i])")
    Write-Output ("{0,5:F1}s   {1}" -f ($starts[$i]/$fps),$names[$i])
}
[IO.File]::WriteAllLines([IO.Path]::GetFullPath($meta),[string[]]$lines,[Text.Encoding]::ASCII)
Write-Output "$size at $fps fps / $fresh sampled frames out of $count"
& $Encoder -v warning -hide_banner -n -f rawvideo -pixel_format rgb24 -video_size $size -framerate $fps -i $raw.FullName -f ffmetadata -i $meta -map 0:v:0 -map_metadata 1 -map_chapters 1 -vf "vflip,tpad=stop_mode=clone:stop=$hold" -an -c:v libx264 -threads 5 -preset fast -crf 17 -pix_fmt yuv420p -movflags +faststart $Target
if($LASTEXITCODE){throw 'Video encoding failed'}
& $Encoder -v error -xerror -i $Target -map 0:v:0 -f null -
if($LASTEXITCODE){throw 'Video decode check failed'}
Write-Output "Video decoded successfully. SHA-256 $((Get-FileHash -LiteralPath $Target).Hash)"
