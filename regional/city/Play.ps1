# User-launched read-only city playback. Background tasks use Run.ps1.
[CmdletBinding()]
param([switch]$Baseline,[switch]$Check)
$ErrorActionPreference='Stop'
$evidence=Join-Path $PSScriptRoot 'evidence'
$path=Join-Path $evidence 'view'
$settings=@{}
if(!$Baseline){
    $choice=Get-Content -LiteralPath "$path\current.json" -Raw|ConvertFrom-Json
    $key=$choice.trial+'-'+$choice.control
    if($key -cnotmatch '^[a-zA-Z0-9]+-[a-zA-Z0-9]+$' -or $choice.rehearsal -cnotmatch '^[a-zA-Z0-9]+$'){throw 'Bad replay selection.'}
    $proof=Get-Content -LiteralPath "$evidence\street\$($choice.trial)\verification.json" -Raw|ConvertFrom-Json
    $test=Get-Content -LiteralPath "$path\$($choice.rehearsal)\view.json" -Raw|ConvertFrom-Json
    if($proof.mechanism_verified -ne $true -or $test.rehearsed_transport -ne $true -or
       ($test.sources -join ' ') -cne ($choice.control+' '+$choice.trial) -or $test.max_outside -ne 0){
        throw 'Unverified road or viewer.'
    }
    $settings.Compare=$key
    if($choice.overview){
        if($choice.overview -cnotmatch '^[a-zA-Z0-9]+$'){throw 'Invalid overview receipt.'}
        $qa=Get-Content -LiteralPath "$path\$($choice.overview)\view.json" -Raw|ConvertFrom-Json
        if($qa.anchor -ne 32768 -or $qa.rehearsed_transport -ne $true -or
            $qa.overview -ne $choice.overview_sha256 -or $qa.max_outside -ne 0 -or
            (Get-FileHash -LiteralPath "$path\$key\overview.json").Hash -ne $choice.overview_sha256){
            throw 'Full interval has changed.'
        }
        $settings.Overview=$true
        if($choice.breakdown){
            if($qa.breakdown.Count -ne 2){throw 'Unverified citywide chart.'}
            if($choice.directions_sha256 -cne $qa.directions.file -or $qa.directions.cells -ne 1024 -or
                (Get-FileHash -LiteralPath "$path\$key\directions.json").Hash -ne $choice.direction_spec -or
                (Get-FileHash -LiteralPath "$path\$key\directions.csv").Hash -ne $choice.directions_sha256){
                throw 'Directional comparison changed.'
            }
            if($choice.intervention -and (($choice.intervention -join ' ') -cne ($qa.intervention -join ' ') -or
               $choice.action_source -cne $qa.action_source -or
               (Get-FileHash -LiteralPath "$evidence\street\$($choice.trial)\actions.csv").Hash -ne $choice.action_source)){
                throw 'Admission clock changed.'
            }
            $settings.Breakdown=$true
        }
        if($choice.scene){
            if($choice.scene -cnotmatch '^[A-Za-z0-9]+$' -or $choice.scene -cne $qa.scene.run -or
               $qa.scene.video_sha256 -cne $choice.scene_sha256 -or $qa.scene.return_to_road -ne $true){
                throw 'The player does not match the street rehearsal.'
            }
            $settings.Scene=$choice.scene
        }
    }
    $path=Join-Path $path $key
}
$map=Get-Content -LiteralPath "$path\maps.json" -Raw|ConvertFrom-Json
$files=@('roads.csv','timeline.csv','overlay.bin')
if(!$Baseline){
    $files+='trial.txt'
    if(($map.names -join ' ') -cne ($test.sources -join ' ') -or $map.comparison.middle -ne $test.anchor -or
       (Get-FileHash -LiteralPath "$path\maps.json").Hash -ne $choice.maps_sha256){throw 'Replay timeline changed.'}
}
foreach($file in $files){
    if((Get-FileHash -LiteralPath "$path\$file").Hash -ne $map.files.$file){throw "Replay data changed at $file"}
}
$label='replay-'+[DateTime]::UtcNow.ToString('yyyyMMddHHmmssfff')
& "$PSScriptRoot\Run.ps1" -Name $label -Mode View -Player Graphics -Site 3 -Frames 512 -Capture Watch -CompileOnly:$Check @settings
