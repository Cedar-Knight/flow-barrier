# Resolve verified local footage before launching either player. The input is
# fixed to a single build output. The run identifier never names an executable.
param([string]$Name,[string]$Root,[string]$Pair)
$ErrorActionPreference='Stop'
if($Name -cnotmatch '^[a-zA-Z0-9]+$' -or $Pair -cnotmatch '^[a-zA-Z0-9]+-[a-zA-Z0-9]+$'){
    throw 'Invalid clip or pair name.'
}
$city=Split-Path $PSScriptRoot -Parent
$files=Join-Path $city ("evidence\film\"+$Name)
$street=Join-Path $city ("evidence\street\"+$Name)
function Read-SceneRecord([string]$Path) {
    Get-Content -Raw -LiteralPath $Path -Encoding utf8 | ConvertFrom-Json
}
$source=Read-SceneRecord "$files\film.json"
$cuts=Read-SceneRecord "$files\highlight.json"
$trial=Read-SceneRecord "$street\verification.json"
$map=Read-SceneRecord "$city\evidence\view\$Pair\maps.json"
$movie=Join-Path $Root 'output\Tidal-City-Street.mp4'
$road=(Import-Csv -LiteralPath "$street\strip.csv").segment -join ' '
if($Name -cin @($map.names) -or $Name -cne $cuts.run -or $Name -cne $source.name -or
   $road -cne ($map.comparison.segments -join ' ') -or $trial.mechanism_verified -ne $true -or
   $trial.rail.verified -ne $true -or $trial.rail.body.contacts -ne 0 -or
   $trial.vehicles.borrowed.linked -lt 1 -or $source.verified_counters_and_arrows -ne $true -or
   $source.partial -ne $false -or $source.rail.ledger -cne $trial.rail.files.'rail.csv' -or
   $source.rail.visibility.Count -ne 2 -or $source.digest -cne $cuts.source_sha256 -or
   $source.fps -ne $cuts.fps -or $cuts.decoded -le 0 -or $cuts.max_frame_mean_error -ge 6){
    throw 'Footage was not verified as an independent rail trial on this road.'
}
foreach($leg in $source.rail.visibility){
    if($leg.frames -lt 60 -or 100*$leg.confirmed -lt 65*$leg.frames){throw 'Incomplete rail evidence.'}
}
if((Get-FileHash -LiteralPath $movie -Algorithm SHA256).Hash -ne $cuts.video_sha256){
    throw 'The street recording changed.'
}
[PSCustomObject]@{ Path=$movie; Digest=$cuts.video_sha256; Rate=[int]$cuts.fps; Frames=[int]$cuts.decoded }
