[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-zA-Z0-9_-]+$')][string]$Name,
    [ValidateSet('Morning','Evening','Balanced')][string]$Profile='Morning',
    [ValidateSet('preview','suite','movie','compare','fault','menu')][string]$Test='preview',
    [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
    [int]$Width=1600,[int]$Height=900,
    [switch]$Truck,[switch]$EntryRule
)
$ErrorActionPreference='Stop'
if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Do not touch the open game.'}
if(!(Get-Process -Name steam -ErrorAction SilentlyContinue)){throw 'Use Steam first.'}
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..\build\regional\show'))
$folder=Join-Path $root $Name
if(Test-Path -LiteralPath $folder){throw 'Choose a new session folder'}
& (Join-Path $PSScriptRoot '..\Build.ps1') -Mode Test -Game $Game -Install
[void][IO.Directory]::CreateDirectory($folder)
& (Join-Path $PSScriptRoot 'Stamp.ps1') -Folder $folder -Game $Game
Set-Content -LiteralPath (Join-Path $folder 'launch.txt') -Encoding ascii -Value 'TidalBarrier.v2'
$drive=if($Truck){'Truck'}else{'Spine'}
$rule=if($EntryRule){'Entry'}else{'Pair'}
Set-Content -LiteralPath (Join-Path $folder 'options.txt') -Encoding ascii -Value @($Profile,$drive,$rule)
if($Test -eq 'movie'){
    Set-Content -LiteralPath (Join-Path $folder 'record.txt') -Encoding ascii -Value 'synchronized'
}elseif($Test -eq 'menu'){
    Set-Content -LiteralPath (Join-Path $folder 'test-menu.txt') -Encoding ascii -Value 'menu'
}elseif($Test -ne 'preview'){
    Set-Content -LiteralPath (Join-Path $folder ($Test+'.txt')) -Encoding ascii -Value $Test
}
$arguments="-screen-fullscreen 0 -screen-width $Width -screen-height $Height -logFile " + '"' + $folder + '\player.log"'
$proc=Start-Process -FilePath (Join-Path $Game 'Cities.exe') -ArgumentList $arguments -WorkingDirectory $Game -WindowStyle Hidden -PassThru -Environment @{TIDAL_BARRIER=$folder;SteamAppId='255710';SteamGameId='255710'}
Write-Output "Tidal 2 test $folder PID $($proc.Id)"
$watch=[Diagnostics.Stopwatch]::StartNew()
$session=Join-Path $folder 'session.log'
$stop=Join-Path $folder 'stop.txt'
while(!$proc.WaitForExit(2600)){
    if((Test-Path -LiteralPath $session) -and !(Test-Path -LiteralPath $stop)){
        $tail=Get-Content -LiteralPath $session -Tail 30 -Encoding utf8 -ErrorAction SilentlyContinue
        if((($tail -join [Environment]::NewLine) -cmatch 'ERROR |TEST TIMEOUT|MENU failed') -or $watch.Elapsed.TotalSeconds -gt 1730){
            Set-Content -LiteralPath $stop -Encoding ascii -Value 'stop'
        }
    }
    if($watch.Elapsed.TotalSeconds -gt 1800){throw "Review the dedicated session log in $folder."}
}
$log=Get-Content -LiteralPath (Join-Path $folder 'session.log') -Raw -Encoding utf8
if($log.Contains('ERROR') -or $log.Contains('TEST TIMEOUT') -or !$log.Contains('COMPLETE round=')){throw "Review $folder"}
Write-Output "$Name completed"
