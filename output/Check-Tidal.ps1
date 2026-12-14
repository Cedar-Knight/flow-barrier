# Reproduce Tidal Sight measurements on a clean copy. No Steam, game install or external Python.
[CmdletBinding()]
param([switch]$Full,[switch]$FilesOnly)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$archives=[ordered]@{
    'Tidal-Vision.zip'='22d70a7afa6989d249163467c324b68472a154233517af32901801f67e9cc4a9'
    'Tidal-Vision-Evidence.zip'='e719479ffe8db74a9bd69372592e4b58e6afbf28d506d0a8272940702d53d963'
}
$optional=[ordered]@{
    'Tidal-Watch.zip'='9c870621ac8285d0e042296978073f32b718daa4cac9a3e64dad06d8a7b32cc4'
    'Tidal-Regional-2.1.1.zip'='b1d0930c9a457c791d1beb16ab0fc8bf580d540622a8093c1f5191200a0fcc33'
    'Tidal-Regional-Evidence.zip'='a450440c1e4b9560ee19a3887ffe1b3abe0e7227ca2df08baeddee18ee865c84'
    'pdf\Tidal-Vision-Results.pdf'='b871df8e9e5b1762df89cd5ba31e27a0a2f3a2a315dacb8cf2e478e657e203c2'
    'pdf\Tidal-Regional-Results.pdf'='126c9520c14ecbf5a9f41852368088d30d635622d54d1932b6c0af02ebf41ae9'
    'pdf\Tidal-Camera-Check.pdf'='3f91bc501521b536231c25f5171ad621d9bb797f82574319a8596099afbfec8a'
}

function Confirm-TidalPackage([string]$file,[string]$expected){
    $actual=(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
    if($actual -ne $expected){throw ('Different file. Stopped before extraction. '+$file)}
    Write-Output ('[SHA256] '+[IO.Path]::GetFileName($file))
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
$streams=@()
$temporary=$null
$entered=$false
$homeFolder=(Get-Item -LiteralPath $PSScriptRoot).FullName
$folderName='.tidal-'+[Guid]::NewGuid().ToString('N')
$prefix=[IO.Path]::Combine($homeFolder,$folderName)
try {
    foreach($entry in $archives.GetEnumerator()){
        $file=Join-Path $homeFolder $entry.Key
        $streams+=[IO.File]::Open($file,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
        Confirm-TidalPackage $file $entry.Value
    }
    foreach($entry in $optional.GetEnumerator()){
        $file=Join-Path $homeFolder $entry.Key
        if(Test-Path -LiteralPath $file -PathType Leaf){Confirm-TidalPackage $file $entry.Value}
        else {Write-Output ('[Optional file absent] '+$entry.Key)}
    }
    if($FilesOnly){Write-Output 'Package hashes match. No calculations requested.';return}
    if($prefix.Length -gt 132){throw 'Use a shorter local directory for the archives and this script.'}
    if(Test-Path -LiteralPath $prefix){throw 'Scratch directory already exists.'}
    $temporary=(New-Item -Path $prefix -ItemType Directory -ErrorAction Stop).FullName
    if($temporary -cne $prefix){throw 'Unexpected directory.'}
    Write-Output 'Reading both archives. No game or installer will run.'
    $mod=Join-Path $temporary 'mod'
    $data=Join-Path $temporary 'data'
    [IO.Compression.ZipFile]::ExtractToDirectory((Join-Path $homeFolder 'Tidal-Vision.zip'),$mod)
    [IO.Compression.ZipFile]::ExtractToDirectory((Join-Path $homeFolder 'Tidal-Vision-Evidence.zip'),$data)
    $python=Join-Path $mod 'engine\python.exe'
    # The embedded interpreter intentionally ignores ambient site packages and script paths.
    $entryPoint="import sys,pathlib,runpy; sys.argv=sys.argv[1:]; p=pathlib.Path(sys.argv[0]).resolve(); sys.path.insert(0,str(p.parent)); runpy.run_path(str(p),run_name='__main__')"
    Push-Location -LiteralPath $data
    $entered=$true
    $jobs=@(
        'regional/sight/dev/bundle.py --check-tree'
        'regional/sight/replicate.py'
        'regional/vision/crosscheck.py'
        'regional/commission/assess.py'
    )
    if($Full){
        $jobs+=@(
            'regional/vision/line_support.py'
            'regional/vision/partitions.py'
            'regional/sight/paired.py'
            'regional/sight/replay_check.py'
            'regional/sight/rate_check.py'
            'regional/sight/shadow_check.py'
            'regional/sight/direction_check.py'
            'regional/sight/test_stock.py'
            'regional/sight/stock_trial.py'
            'regional/sight/stock_check.py'
            'regional/sight/ballots.py'
            'regional/sight/fixed_check.py'
            'regional/sight/subsets.py'
            'regional/sight/road.py'
            'regional/sight/mast.py'
            'regional/sight/acceptance.py'
            'regional/bridge/recheck.py'
            'regional/sight/dev/reel.py'
            'regional/confirm/census.py'
            'regional/confirm/judge.py'
            'regional/bridge/exposure.py'
            'regional/bridge/site_check.py'
            'regional/curb/evaluate.py confirm'
            'regional/curb/evaluate.py curb'
            'regional/curb/busy_score.py'
            'regional/commission/observe.py'
            'regional/curb/geometry.py'
            'regional/curb/replay.py survey'
        )
    }
    $number=0
    foreach($job in $jobs){
        $number++
        Write-Output ("[$number/"+$jobs.Count+'] '+$job)
        $argv=$job.Split(' ')
        $command=$entryPoint
        if($job -ceq 'regional/sight/stock_trial.py'){
            # The stock ledger was written with Python 3.10. The bundled 3.13 sum
            # rounds a few density averages differently. Reproduce the original
            # left-to-right addition in that single module. Keep byte equality.
            Write-Output 'Using the original sequential addition for the density column check.'
            $command=$entryPoint.Replace('runpy.run_path', 'import stock,operator,functools; stock.sum=lambda items,start=0:functools.reduce(operator.add,items,start); runpy.run_path')
        }
        $result=& $python -I -B -X utf8 -c $command @argv
        if($LASTEXITCODE -ne 0){$result;throw ('Check failed. '+$job)}
        if($number -eq 2){$result}
        elseif($job -eq 'regional/commission/assess.py'){$result | Select-Object -First 1}
        elseif($job -eq 'regional/vision/crosscheck.py'){$result | Where-Object {$_ -match '^units02-holdout |^Verified 5 cities'}}
        else{Write-Output 'OK'}
    }
    Write-Output ('PASS. '+$number+' checks completed on the extracted Tidal Sight evidence.')
    Write-Output 'This reproduces recorded game data. It does not run new traffic or re-train a model.'
}
finally {
    if($entered){Pop-Location}
    foreach($stream in $streams){$stream.Dispose()}
    if($temporary -and $temporary -ceq $prefix -and (Test-Path -LiteralPath $temporary -PathType Container)){
        $current=Get-Item -LiteralPath $temporary -Force
        $resolved=(Resolve-Path -LiteralPath $temporary).ProviderPath
        if($resolved -cne $prefix -or $current.Parent.FullName -cne $homeFolder -or $current.Name -cne $folderName -or
            ($current.Attributes -band [IO.FileAttributes]::ReparsePoint)){
            throw 'Unexpected scratch path. Automatic removal skipped.'
        }
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
