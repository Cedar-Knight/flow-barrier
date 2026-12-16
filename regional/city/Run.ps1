[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]{1,40}$')][string]$Name,
    [ValidateSet('Base','Clock','Street','Camera','View')][string]$Mode='Base',
    [ValidateSet('Graphics','Headless','Batch')][string]$Player='Headless',
    [ValidateRange(0,3)][int]$Site=0,
    [ValidateRange(128,16384)][int]$Request=1024,
    [ValidateRange(128,24576)][int]$Hold=4608,
    [ValidateRange(-1,32768)][int]$Drop=-1,
    [switch]$Repath,
    [switch]$Shadow,
    [switch]$Gap,
    [switch]$Drain,
    [switch]$TurnLimit,
    [switch]$WestInlet,
    [switch]$LaneRefresh,
    [switch]$Rail,
    [switch]$Inset,
    [switch]$Centre,
    [switch]$Bow,
    [switch]$Grade,
    [switch]$Channel,
    [switch]$CurbFreeze,
    [switch]$ArrivalGate,
    [switch]$DepartureGate,
    [switch]$EndGuard,
    [switch]$Dry,
    [switch]$Reverse,
    [ValidateSet('Strict','Moving','Verified','Civil','Stable')][string]$Eligibility='Civil',
    [ValidatePattern('^[0-9,]+$')][string]$Budgets='5',
    [ValidateRange(1,8)][int]$Readers=2,
    [ValidateRange(3,16)][int]$Period=8,
    [ValidateRange(0,240)][int]$CaptureRate=0,
    [ValidateSet('Stills','Clip','Rehearsal','Watch','Cycle','Fixtures')][string]$Capture='Stills',
    [ValidatePattern('^[A-Za-z0-9]+-[A-Za-z0-9]+$')][string]$Compare,
    [switch]$Overview,
    [switch]$Breakdown,
    [ValidatePattern('^[A-Za-z0-9]{1,40}$')][string]$Scene,
    [switch]$Film,
    [switch]$ThroughOnly,
    [switch]$Curb,
    [switch]$Separate,
    [switch]$EndSignals,
    [ValidateRange(85,3000)][int]$Rig=350,
    [ValidateRange(60,550)][int]$LensRange=550,
    [ValidateRange(1,5)][int]$Workers=1,
    [ValidateSet('Near','Ranked','Distinct','Spread','Corridor')][string]$Layout='Distinct',
    [ValidateSet('auto','npu','cpu')][string]$Device='auto',
    [ValidateSet('Original','Median','Persistent')][string]$Tracker='Original',
    [switch]$BatchRead,
    [switch]$DepthProbe,
    [ValidateRange(1,3)][int]$Speed=3,
    [ValidateRange(512,61440)][int]$Frames=8192,
    [string]$Game='D:\steam\steamapps\common\Cities_Skylines',
    [string]$Workshop='D:\steam\steamapps\workshop\content\255710\1637663252',
    [switch]$CompileOnly
)
$ErrorActionPreference='Stop'
$watch=$Capture -eq 'Watch'
if($Grade -and $Capture -ne 'Fixtures'){throw 'Probe the cross section in a paused fixture survey.'}
if($Capture -eq 'Fixtures' -and ($Mode -ne 'View' -or $Player -ne 'Graphics' -or $Frames -ne 512 -or
   $Compare -or $Scene -or $Site -ne 3 -or $Reverse)){throw 'Use Fixtures on the paused stock scene only.'}
if($watch -and ($Mode -ne 'View' -or $Player -ne 'Graphics' -or $Frames -ne 512 -or $Name -notlike 'replay-*')){
    throw 'Watch is reserved for the user-opened, read-only replay.'
}
if($Capture -eq 'Rehearsal' -and $Mode -ne 'View'){throw 'Rehearsal requires View.'}
if($Dry -and $Mode -ne 'Street'){throw 'Use fixed weather only for a Street experiment.'}
if($Reverse -and $Mode -notin @('Street','View')){throw 'Use reverse orientation on a Street or View only.'}
if($Frames%8){throw 'Use a whole number of sample intervals.'}
$extended=$Frames -gt 32768 -and !$Film
if($extended -and (!$LaneRefresh -or $Player -ne 'Headless' -or $Mode -ne 'Street')){
    throw 'Extra time is limited to separate street films and lane-refresh diagnostics.'
}
# Use the same longer wall-time watchdog on both paced ranking runs.
# This does not increase the permitted sample count or change the clocks.
if($DepthProbe -and ($Mode -ne 'Camera' -or $Player -ne 'Graphics' -or $Layout -ne 'Corridor' -or
   $Budgets -ne '5' -or $BatchRead -or $Frames -gt 8192 -or $Site -notin @(0,3) -or $Tracker -ne 'Persistent')){
    throw 'Depth checks require five direct RGB cameras on Site 3 or the Site 0 busy-road check.'
}
$longCamera=$Mode -eq 'Camera' -and $CaptureRate -gt 0 -and $Frames -ge 12288 -and $Frames -le 32768
if($longCamera){$extended=$true}
if($Compare -and $Mode -ne 'View'){throw 'Historical pair requires View mode.'}
if($Overview -and (!$Compare -or $Capture -notin @('Watch','Rehearsal','Clip','Cycle'))){throw 'Use the comparison player for the full interval.'}
if($Overview -and $Capture -eq 'Clip' -and (!$Breakdown -or $Scene)){throw 'Record the overview with the distribution and directional panel. Street films have a separate source.'}
if($Capture -eq 'Cycle' -and (!$Overview -or !$Breakdown -or $Scene -or $Site -ne 3 -or
   $Frames -ne 512 -or $Player -ne 'Graphics')){throw 'Use Cycle with the paired city overview only.'}
if($Breakdown -and !$Overview){throw 'Full-interval categories require the full map.'}
if($Scene -and (!$Overview -or $Mode -ne 'View' -or $Site -ne 3)){throw 'Use verified footage with the whole-run comparison.'}
if($Film -and ($Mode -ne 'Street' -or $Player -ne 'Graphics' -or $Speed -ne 1 -or $CaptureRate -lt 12 -or $CaptureRate -gt 60)){
    throw 'Use -Film with Street Graphics speed 1 and a capture rate from 12 to 60.'
}
if(($Repath -or $Shadow) -and ($Mode -ne 'Street' -or ($Repath -and $Shadow))){throw 'Choose a single Street routing mode.'}
if($Drain){
    if($Mode -ne 'Street' -or $Shadow){throw 'Search admission is restricted to an active Street trial.'}
    $Gap=$true
    $Separate=$true
}
if($Separate){$Curb=$true}
if($LaneRefresh -and ($Mode -ne 'Street' -or $Shadow -or $Site -ne 3)){
    throw 'The lane-only update is surveyed only on the four-link test road.'
}
if($WestInlet -and ($Mode -ne 'Street' -or $Shadow -or !$EndSignals -or !$Drain -or !$Reverse -or $Site -ne 3 -or $Hold%32)){
    throw 'The west inlet requires a reverse Site 3 loan with the search gate, existing light and a hold divisible by 32.'
}
if($TurnLimit -and ($Mode -ne 'Street' -or $Shadow -or !$EndSignals -or !$Drain -or $Reverse -or $Site -ne 3)){
    throw 'The side-turn test requires a forward Site 3 loan with the search gate and existing light.'
}
if($Inset -and !$Rail){throw 'The inset is only surveyed for Rail.'}
if($Rail -and ($Mode -ne 'Street' -or $Shadow -or !$EndSignals -or !$Drain -or $Site -ne 3)){
    throw 'The articulated rail requires the surveyed Site 3 strip, gate and light.'
}
if($Rail -and $Reverse -and (!$Inset -or !$Channel -or !$WestInlet -or !$LaneRefresh -or $ArrivalGate -or $CurbFreeze)){
    throw 'West rail requires the measured inset, inner inlet, channel and lane refresh. Leave kerb access in its original state.'
}
if($DepartureGate -and (!$Bow -or !$ArrivalGate)){throw 'Departure screen requires the bowed rail and arrival gate.'}
if($Bow -and (!$Centre -or !$Channel -or !$EndGuard -or !$ArrivalGate)){throw 'Bow requires the screened eastbound road-centre channel.'}
if($Centre -and (!$Rail -or $Inset -or $Reverse -or !$EndGuard)){throw 'The road-centre profile requires the eastbound rail with EndGuard. Select one initial position.'}
if($EndGuard -and (!$ArrivalGate -or (!$Inset -and !$Centre) -or $Reverse)){throw 'EndGuard requires the five or six metre eastbound test with ArrivalGate.'}
if($ArrivalGate -and (!$Channel -or !$LaneRefresh -or $CurbFreeze)){
    throw 'Arrival filtering requires Channel and LaneRefresh without CurbFreeze.'
}
if(($Channel -or $CurbFreeze) -and (!$Rail -or (!$Reverse -and !$TurnLimit))){
    throw 'Use the interior channel with the measured entry controls and rail.'
}
if($Gap -and $Mode -ne 'Street'){throw 'Gap selection is available only for Street.'}
if($Curb){$ThroughOnly=$true}
if($EndSignals -and $Mode -ne 'Street'){throw 'Manual phases require a Street trial.'}
if($ThroughOnly -and ($Mode -ne 'Street' -or $Shadow)){throw 'Use the through-lane template only on an active Street run.'}
if($Mode -in @('Camera','View') -and $Player -eq 'Headless'){throw 'No image experiment on the Null renderer.'}
$root=(Get-Item -LiteralPath "$PSScriptRoot\..\..").FullName
$base=Join-Path $root 'build\regional\city'
$bin=Join-Path $base ('bin-'+$Mode)
if($CompileOnly){$bin=Join-Path $base ('check-'+$Mode)}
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
$paths=@("$base\generated","$PSScriptRoot\src")
if($extended){$refs+='/define:CITY_EXTENDED'}
if($Mode -in @('Street','Camera','View')){
    $tool+=@("$PSScriptRoot\configure.py","$PSScriptRoot\plan\streets.csv")
    $paths+=@("$PSScriptRoot\road")
}
if($Mode -eq 'View' -or $Film){$paths+=@("$PSScriptRoot\screen")}
if($Rail){
    $metres=if($Centre){6}elseif($Inset){5}else{4}
    $shape=@()
    if($Bow){$refs+='/define:CITY_BOW';$shape=@('bow')}
    & $python -B "$PSScriptRoot\spine\build.py" $metres @shape
    if($LASTEXITCODE){throw 'Rail preparation failed.'}
    $refs+='/define:CITY_RAIL'
    $paths+=@("$base\spine","$PSScriptRoot\spine")
    $tool+=@("$PSScriptRoot\spine\build.py","$PSScriptRoot\..\show\src\Articulation.cs")
}
if($WestInlet){
    $refs+='/define:CITY_WEST'
    $paths+=@("$PSScriptRoot\west")
}
if($TurnLimit){
    $refs+='/define:CITY_TURN'
    $paths+=@("$PSScriptRoot\turns")
}
if($Channel -or $CurbFreeze){
    $paths+=@("$PSScriptRoot\channel")
    if($Channel){$refs+='/define:CITY_CHANNEL'}
    if($EndGuard){$refs+='/define:CITY_END_GUARD'}
    if($ArrivalGate){$refs+='/define:CITY_ARRIVAL'}
    if($DepartureGate){$refs+='/define:CITY_DEPARTURE'}
    if($CurbFreeze){$refs+='/define:CITY_CURB_FREEZE'}
}
if($EndSignals){
    $manager=Join-Path $Workshop 'TrafficManager.dll'
    $core=Join-Path $Workshop 'CSUtil.Commons.dll'
    $refs+=@('/define:CITY_PHASES',"/reference:$manager","/reference:$core")
    $tool+=@($manager,$core)
    $paths+=@("$PSScriptRoot\signal")
}
if($Curb){
    $harmony=Join-Path (Split-Path -Parent $Workshop) '2040656402\CitiesHarmony.Harmony.dll'
    $provider=Join-Path $Workshop 'CitiesHarmony.API.dll'
    $refs+=@('/define:CITY_CURB',"/reference:$harmony","/reference:$provider")
    $tool+=@($harmony,$provider)
    $paths+=@("$PSScriptRoot\access")
}
if($Film){
    $refs+='/define:CITY_FILM'
    $paths+=@("$PSScriptRoot\film")
}
if($Film -or $Scene){
    $encoder=Join-Path $root 'build\demo\encoder\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe'
    if(!(Test-Path -LiteralPath $encoder -PathType Leaf)){throw 'Demo encoder not found.'}
    $tool+=@($encoder)
    if($Scene){
        $clipData=& "$PSScriptRoot\view\Stage.ps1" -Name $Scene -Root $root -Pair $Compare
        $tool+=@("$PSScriptRoot\view\Stage.ps1")
    }
}
if($Mode -eq 'View'){
    $refs+='/define:CITY_VIEW'
    if($watch){$refs+='/define:CITY_WATCH'}
    if($Capture -eq 'Fixtures'){
        if($Grade){$refs+='/define:CITY_GRADE'}
        $harmony=Join-Path (Split-Path -Parent $Workshop) '2040656402\CitiesHarmony.Harmony.dll'
        $provider=Join-Path $Workshop 'CitiesHarmony.API.dll'
        $refs+=@("/reference:$harmony","/reference:$provider")
        $tool+=@($harmony,$provider)
        $paths+=@("$PSScriptRoot\fixtures")
    }else{
        $paths+=@("$PSScriptRoot\view")
        $tool+=@("$PSScriptRoot\view\pair.py")
    }
}
if($Mode -eq 'Camera'){
    $sensorFiles=Join-Path $base 'optics'
    if($CompileOnly){
        $sensorFiles=Join-Path $bin 'optics'
        & $python -B "$PSScriptRoot\optics\prepare.py" $Tracker --check
    }else{
        & $python -B "$PSScriptRoot\optics\prepare.py" $Tracker
    }
    if($LASTEXITCODE){throw 'Optics staging failed.'}
    $paths+=@($sensorFiles,"$PSScriptRoot\optics")
    if($DepthProbe){
        & $python -B "$PSScriptRoot\optics\depth.py"
        if($LASTEXITCODE){throw 'Depth checks could not be staged.'}
        $paths+=@("$base\depth")
        $refs+='/define:CITY_DEPTH'
        $tool+=@("$PSScriptRoot\optics\depth.py","$PSScriptRoot\..\vision\game\Station.cs")
    }
    if($Layout -eq 'Corridor'){$tool+=@("$PSScriptRoot\..\data\fix\segments.csv")}
    $tool+=@("$PSScriptRoot\optics\prepare.py","$PSScriptRoot\optics\texture.py","$PSScriptRoot\optics\median.py","$PSScriptRoot\optics\occupied.py","$PSScriptRoot\plan\poses.csv")
}
$src=@(Get-ChildItem -LiteralPath $paths -Filter '*.cs' -File | Sort-Object FullName | ForEach-Object FullName)
if($Mode -eq 'Camera'){$refs+='/define:CITY_RGB'}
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
if($extended){
    $reason=if($longCamera){'camera-watchdog'}else{'long-follow-up'}
    Set-Content "$folder\extended.txt" -Encoding ascii -Value $reason
}
Set-Content -LiteralPath "$folder\survey.txt" -Value @('Fix the Traffic',"$Frames") -Encoding ascii
Set-Content -LiteralPath "$folder\lab.txt" -Value @($Mode,"$Speed",$Player) -Encoding ascii
if($Film){
    Set-Content -LiteralPath "$folder\film.txt" -Value @("$CaptureRate",$encoder) -Encoding utf8
}
if($Mode -eq 'View'){
    if($Scene){
        Set-Content -LiteralPath "$folder\scene.txt" -Value @($encoder,$clipData.Path,$Scene,"$($clipData.Rate)","$($clipData.Frames)",$clipData.Orientation,$clipData.Chapters) -Encoding utf8
        Set-Content -LiteralPath "$folder\scene-digest.txt" -Value $clipData.Digest -Encoding ascii
    }
    $data=Join-Path $PSScriptRoot 'evidence\view'
    $files=@('roads.csv','timeline.csv','overlay.bin')
    if($Compare){
        $data=Join-Path $data $Compare
        $files+='trial.txt'
    }
    $map=Get-Content "$data\maps.json" -Raw|ConvertFrom-Json
    if($Compare){
        $known=@(Import-Csv "$PSScriptRoot\plan\streets.csv" | Where-Object { $_.screen -eq 'test' })
        $listed=$known[$Site].segments
        $back=$listed.Split(' ')
        [array]::Reverse($back)
        if(($map.comparison.segments -join ' ') -ceq ($back -join ' ')){$Reverse=$true}
        if($Reverse){$listed=$back -join ' '}
        if(($map.comparison.trial+'-'+$map.comparison.control) -cne $Compare -or
           ($map.comparison.segments -join ' ') -cne $listed){throw 'Wrong study road or pair.'}
    }elseif(($map.names -join ',') -cne 'quietB,quietC' -or $map.comparison){throw 'Missing untreated reference.'}
    foreach($leaf in $files){
        if((Get-FileHash -LiteralPath "$data\$leaf").Hash -ne $map.files.$leaf){throw 'Historical input changed.'}
        Copy-Item -LiteralPath "$data\$leaf" -Destination $folder
    }
    Copy-Item -LiteralPath "$data\maps.json" -Destination $folder
    if($Overview){
        if($Breakdown){
            Set-Content "$folder\breakdown.txt" -Value 'display-precision-v1' -Encoding ascii
            $group=Get-Content -LiteralPath "$data\directions.json" -Raw | ConvertFrom-Json
            if(($group.names -join ' ') -cne ($map.names -join ' ') -or $group.bin_ticks -ne 128 -or
               $group.min_samples -ne 8 -or (Get-FileHash -LiteralPath "$data\directions.csv").Hash -ne $group.file){
                throw 'Wrong directional evidence.'
            }
            Copy-Item -LiteralPath "$data\directions.csv" -Destination $folder
            $streetDir=Join-Path $PSScriptRoot ("evidence\street\"+$map.comparison.trial)
            $story=Get-Content -LiteralPath "$streetDir\verification.json" -Raw | ConvertFrom-Json
            $events=@(Import-Csv -LiteralPath "$streetDir\actions.csv" | Where-Object {
                $_.action -in @('ASK','WITHDRAW','OPEN','ASK_RETURN','RETURN_WITHDRAW','RESTORED')
            })
            if($story.search_gate.verified -ne $true -or
               ($events.action -join ' ') -cne 'ASK WITHDRAW OPEN ASK_RETURN RETURN_WITHDRAW RESTORED' -or
               [int]$events[3].tick -ne $story.search_gate.requested -or [int]$events[4].tick -ne $story.search_gate.until -or
               ($events[1,2,4,5].tick -join ' ') -cne ($map.comparison.stages -join ' ')){
                throw 'Missing or inconsistent admission clock.'
            }
            Set-Content -LiteralPath "$folder\intervention.txt" -Value ($events.tick -join ' ') -Encoding ascii
        }
        $totals=Get-Content "$data\overview.json" -Raw|ConvertFrom-Json
        if(($totals.names -join ' ') -cne ($map.names -join ' ')){throw 'Wrong whole-run inputs.'}
        foreach($leaf in 'maps.json','total.csv','link_counts.csv'){
            if((Get-FileHash -LiteralPath "$data\$leaf").Hash -ne $totals.files.$leaf){throw 'Whole-run inputs changed.'}
            if($leaf -ne 'maps.json'){Copy-Item -LiteralPath "$data\$leaf" -Destination $folder}
        }
        Copy-Item -LiteralPath "$data\overview.json" -Destination $folder
    }
    Set-Content "$folder\capture.txt" -Value $Capture -Encoding ascii
}
if($Mode -in @('Street','Camera','View')){
    if($Dry){Set-Content "$folder\weather.txt" -Encoding ascii -Value 'dry-v1'}
    if($Reverse){Set-Content "$folder\reverse.txt" -Encoding ascii -Value 'reverse-chain'}
    & $python -B "$PSScriptRoot\configure.py" $folder $Mode $Site $Request $Hold $Drop $Budgets $Readers $Period $Rig $Layout $Workers $Device
    if($LASTEXITCODE){throw 'Session input error.'}
    if($Repath -and $Mode -eq 'Street'){Set-Content "$folder\repath.txt" -Encoding ascii -Value 'upstream'}
    if($Shadow){Set-Content "$folder\shadow.txt" -Encoding ascii -Value 'observe'}
    if($ThroughOnly){Set-Content "$folder\through.txt" -Encoding ascii -Value 'connect-false'}
    if($Curb){Set-Content "$folder\curb.txt" -Encoding ascii -Value 'require-through-connectivity'}
    if($Separate){Set-Content "$folder\separate.txt" -Encoding ascii -Value 'exclude-sidewalk-transfer'}
    if($EndSignals){Set-Content "$folder\signals.txt" -Encoding ascii -Value 'one-approach-at-a-time'}
    if($Mode -eq 'Street'){Set-Content "$folder\proximity.txt" -Encoding ascii -Value 'all-assigned-every-tick'}
    if($Mode -eq 'Street'){Set-Content "$folder\eligibility.txt" -Encoding ascii -Value $Eligibility}
    if($Gap){Set-Content "$folder\gap.txt" -Encoding ascii -Value 'empty-return'}
    if($Drain){Set-Content "$folder\drain.txt" -Encoding ascii -Value 'no-new-approach'}
    if($TurnLimit){Set-Content "$folder\turn-limit.txt" -Encoding ascii -Value 'side-v1'}
    if($LaneRefresh){Set-Content "$folder\refresh.txt" -Encoding ascii -Value 'lanes-v1'}
    if($WestInlet){Set-Content "$folder\west-inlet.txt" -Encoding ascii -Value 'inner-v1'}
    if($Rail){
        $profile=if($Bow){'bow-v4'}elseif($Centre){'centre-v3'}elseif($Inset){'inset-v2'}else{'surveyed-v1'}
        Set-Content "$folder\rail.txt" -Encoding ascii -Value $profile
        if($Bow){
            $gate=Join-Path $PSScriptRoot 'evidence\fixtures\lamp-gate.csv'
            $meta=Get-Content "$PSScriptRoot\evidence\fixtures\gate.json" -Raw | ConvertFrom-Json
            if($meta.radius_m -ne 0.30 -or $meta.minimum_m -ne 0.05 -or
               (Get-FileHash -LiteralPath $gate).Hash -ne $meta.files.'lamp-gate.csv'){throw 'Changed lamp survey.'}
            Copy-Item -LiteralPath $gate -Destination $folder
            $tool+=@($gate,"$PSScriptRoot\evidence\fixtures\gate.json")
        }
    }
    if($Channel){Set-Content "$folder\channel.txt" -Encoding ascii -Value 'inside-v1'}
    if($EndGuard){Set-Content "$folder\end-guard.txt" -Encoding ascii -Value 'terminal-v1'}
    if($ArrivalGate){Set-Content "$folder\arrivals.txt" -Encoding ascii -Value 'walk-in-v1'}
    if($DepartureGate){Set-Content "$folder\departures.txt" -Encoding ascii -Value 'walk-out-v1'}
    if($CurbFreeze){Set-Content "$folder\curb-freeze.txt" -Encoding ascii -Value 'new-offers-v1'}
    if($Mode -eq 'Camera'){
        Set-Content "$folder\capture.txt" -Encoding ascii -Value "$CaptureRate"
        Set-Content "$folder\tracker.txt" -Encoding ascii -Value $Tracker
        Set-Content "$folder\layout.txt" -Encoding ascii -Value $Layout
        Set-Content "$folder\range.txt" -Encoding ascii -Value $LensRange
        if($DepthProbe){Set-Content "$folder\depth.txt" -Encoding ascii -Value 'sample-1-of-6'}
        if($BatchRead){Set-Content "$folder\batch.txt" -Encoding ascii -Value 'gpu'}
    }
}
(@($dll,$launcher,$scenario,$api,"$managed\Assembly-CSharp.dll","$managed\UnityEngine.dll",$PSCommandPath,"$PSScriptRoot\compose.py")+$tool+$src) | ForEach-Object {
    [pscustomobject]@{name=(Split-Path -Leaf $_);sha256=(Get-FileHash -LiteralPath $_).Hash}
} | Export-Csv -LiteralPath "$folder\versions.csv" -Encoding ascii
$hash=(Get-FileHash -LiteralPath $dll).Hash
$prior=@($env:TIDAL_CITY,$env:SteamAppId,$env:SteamGameId)
$lensPrior=@($env:TIDAL_OPTICAL_HOST,$env:TIDAL_OPTICAL_SCRIPT,$env:TIDAL_OPTICAL_ONNX)
New-Item -ItemType Directory -Path $mod | Out-Null
try{
    Copy-Item -LiteralPath $dll -Destination $copy
    if((Get-FileHash -LiteralPath $copy).Hash -ne $hash){throw 'Installation mismatch.'}
    $env:TIDAL_CITY=$folder
    if($Mode -eq 'Camera'){
        $env:TIDAL_OPTICAL_HOST=Join-Path $root 'build\regional\sight\sealed\engine\python.exe'
        $env:TIDAL_OPTICAL_SCRIPT=Join-Path $base 'optics\camera\worker.py'
        $env:TIDAL_OPTICAL_ONNX=Join-Path $base 'optics\camera\lens.onnx'
    }
    $env:SteamAppId=$env:SteamGameId='255710'
    Write-Output "City Lab $Name $Mode $Player frames=$Frames"
    if($watch){
        # Explicit user playback only. No mute service or listener override.
        $session=Start-Process -FilePath (Join-Path $Game 'Cities.exe') -WorkingDirectory $Game -PassThru -WindowStyle Normal -ArgumentList @(
            '-screen-fullscreen','0','-screen-width','1600','-screen-height','900','-logFile',('"'+$folder+'\player.log"'))
        $session.WaitForExit()
        $status=$session.ExitCode
    }else{
        & $launcher $Game $Player
        $status=$LASTEXITCODE
    }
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
    $env:TIDAL_OPTICAL_HOST,$env:TIDAL_OPTICAL_SCRIPT,$env:TIDAL_OPTICAL_ONNX=$lensPrior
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
