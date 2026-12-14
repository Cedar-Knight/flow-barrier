# Smoke test the unpacked Windows installer without changing the user's mods.
[CmdletBinding()]
param([string]$Package)
$ErrorActionPreference='Stop'
if(Get-Process -Name Cities -ErrorAction SilentlyContinue){throw 'Close the game before this test.'}
$demo=if($Package){(Get-Item -LiteralPath (Join-Path $Package 'regional\show')).FullName}else{Split-Path -Parent $PSScriptRoot}
$bin=Join-Path $demo 'TidalBarrier.dll'
if(!(Test-Path -LiteralPath $bin -PathType Leaf)){throw 'Run this test in an extracted release package.'}
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..\build\regional\show'))
$area=Join-Path $root ('installer test '+[Guid]::NewGuid().ToString('N'))
$folder=(New-Item -ItemType Directory -Path $area).FullName
$store=Join-Path $folder 'Colossal Order\Cities_Skylines\Addons\Mods\TidalBarrier'
$copy=Join-Path $store 'TidalBarrier.dll'
$installer=Join-Path $demo 'Install.ps1'
$uninstaller=Join-Path $demo 'Uninstall.cmd'
$original=$env:LOCALAPPDATA
try {
    $env:LOCALAPPDATA=$folder
    if($folder -eq $original -or (Test-Path -LiteralPath $store)){throw 'Test path is not empty.'}
    foreach($i in 1,2){
        & powershell.exe -NoLogo -NoProfile -NonInteractive -File $installer
        if($LASTEXITCODE -or (Get-FileHash -LiteralPath $copy).Hash -ne (Get-FileHash -LiteralPath $bin).Hash){
            throw 'Unexpected installation.'
        }
    }
    foreach($i in 1,2){
        & $uninstaller
        if($LASTEXITCODE -or (Test-Path -LiteralPath $store)){throw 'Unexpected uninstall result.'}
    }
    & $installer
    # Leave the test fixtures under build for inspection.
    $unknown=Join-Path $store 'other.txt'
    Set-Content -LiteralPath $unknown -Value 'keep' -Encoding Ascii
    foreach($remove in $false,$true){
        $blocked=$false
        try {& $installer -Remove:$remove}
        catch {
            if($_.Exception.Message -notlike 'Existing files*'){throw}
            $blocked=$true
        }
        if(!$blocked -or (Get-Content -LiteralPath $unknown) -ne 'keep'){throw 'Unexpected files were overwritten.'}
    }
    Write-Output 'Passed installation, repeat installation, Uninstall.cmd twice and unknown file protection.'
} finally {
    $env:LOCALAPPDATA=$original
}
