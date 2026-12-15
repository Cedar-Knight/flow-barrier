[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$base=Join-Path $PSScriptRoot '..\..\..\build\regional\city\sound-test'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
New-Item -ItemType Directory -Force -Path $base|Out-Null
$folder=Join-Path $base ([guid]::NewGuid().ToString('N'))
$exe=Join-Path $base 'QuietFixture.exe'
& $compiler /nologo /target:exe /optimize+ "/out:$exe" "$PSScriptRoot\Quiet.cs" "$PSScriptRoot\..\Audio.cs"
if($LASTEXITCODE){throw 'Fixture build failed'}
& $exe "$folder"
$code=$LASTEXITCODE
$read=Import-Csv -LiteralPath "$folder\sound.csv"
$owned=Get-Content -LiteralPath "$folder\exited.txt"
Get-Content "$folder\notices.csv"
$read|Where-Object action -ne 'sample'|Format-Table
if($code -ne 0 -or @($read|Where-Object pid -ne $owned).Count -gt 0){throw "PID or restoration failure $code"}
if(@($read|Where-Object action -eq 'process_exit').Count -ne 1 -or
   @($read|Where-Object action -eq 'attach').Count -lt 1){throw 'Missing exit or session'}
foreach($key in @($read|Where-Object action -eq 'attach')){
    $set=@($read|Where-Object {$_.session -eq $key.session -and $_.action -ne 'end'})
    if($set.Count -lt 2 -or $set[-1].action -ne 'restore' -or $set[-1].muted -ne $key.original_muted -or
       $set[-1].session_level -ne $key.session_level -or
       @($set|Where-Object {$_.action -ne 'restore' -and $_.muted -ne '1'}).Count){throw 'Invalid silent session'}
}
Write-Output "Silent fixture verified at $folder"
