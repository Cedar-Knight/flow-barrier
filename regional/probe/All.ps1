# Captures the five stock scenarios sequentially. New names avoid overwriting observations.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]{1,20}$')][string]$Series,
      [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
      [string]$Workshop='D:\steam\steamapps\workshop\content\255710\1637663252')
$ErrorActionPreference='Stop'
$cases=[ordered]@{dam='By The Dam';fix='Fix the Traffic';ferry='Ferry Empire';garden='City of Gardens';crew='Clean Up Crew'}
foreach($code in $cases.Keys){
    $name=$Series+'-'+$code
    if(Test-Path -LiteralPath (Join-Path $PSScriptRoot "..\..\build\regional\$name")){throw "Run $name already exists."}
}
foreach($code in $cases.Keys){
    & (Join-Path $PSScriptRoot 'Invoke-Probe.ps1') -Run ($Series+'-'+$code) -City $cases[$code] -Frames 8192 -Game $Game -Workshop $Workshop
}
