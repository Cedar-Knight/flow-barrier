[CmdletBinding()]
param([string]$Dll,[switch]$Remove)
$ErrorActionPreference='Stop'
if (!$Dll) {$Dll=Join-Path $PSScriptRoot 'TidalBarrier.dll'}
function Get-TidalDllHash([string]$Path) {
    $algorithm=[Security.Cryptography.SHA256]::Create()
    $stream=$null
    try{
        $stream=[IO.File]::OpenRead($Path)
        return [BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-','')
    } finally {
        if($null -ne $stream){$stream.Dispose()}
        $algorithm.Dispose()
    }
}
if (Get-Process -Name Cities -ErrorAction SilentlyContinue) {throw 'Close the current Cities session first.'}
$mods=Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Addons\Mods'
$homeDir=Join-Path $mods 'TidalBarrier'
$installed=Join-Path $homeDir 'TidalBarrier.dll'
$stamp=Join-Path $homeDir 'tidal-barrier.txt'
$title='TidalBarrier local build v2'
if (Test-Path -LiteralPath $homeDir) {
    $f=Get-Item -LiteralPath $homeDir
    $all=@(Get-ChildItem -LiteralPath $homeDir -Force)
    if (!$f.PSIsContainer -or $f.Parent.FullName -ne $mods -or $f.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -or
        $all.Count -ne 2 -or @($all | Where-Object {$_.PSIsContainer -or $_.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)}).Count -or
        !(Test-Path -LiteralPath $installed -PathType Leaf) -or !(Test-Path -LiteralPath $stamp -PathType Leaf) -or
        (Get-Content -LiteralPath $stamp -Encoding ascii -Raw).Trim() -ne ($title+' '+(Get-TidalDllHash $installed))) {
        throw 'Existing files do not match the local installation. Left unchanged.'
    }
    if ($Remove) {
        Remove-Item -LiteralPath $installed
        Remove-Item -LiteralPath $stamp
        if (@(Get-ChildItem -LiteralPath $homeDir -Force).Count -eq 0) {Remove-Item -LiteralPath $homeDir}
        Write-Output 'Removed the local TidalBarrier installation.'
        return
    }
} elseif($Remove) {Write-Output 'TidalBarrier is already absent.';return}
if (!(Test-Path -LiteralPath $Dll -PathType Leaf)) {throw 'Supply a built TidalBarrier.dll.'}
$Dll=(Get-Item -LiteralPath $Dll).FullName
if ([Reflection.AssemblyName]::GetAssemblyName($Dll).Name -ne 'TidalBarrier') {throw 'Wrong assembly.'}
$hash=Get-TidalDllHash $Dll
if((Test-Path -LiteralPath $installed) -and (Get-TidalDllHash $installed) -eq $hash) {
    Write-Output "TidalBarrier is current. SHA-256 $hash"
    return
}
if (!(Test-Path -LiteralPath $homeDir)){New-Item -ItemType Directory -Path $homeDir -Force|Out-Null}
if ([IO.Path]::GetFullPath($Dll) -ne $installed) {Copy-Item -LiteralPath $Dll -Destination $installed}
if ((Get-TidalDllHash $installed) -ne $hash) {throw 'Installation mismatch.'}
Set-Content -LiteralPath $stamp -Encoding ascii -Value ($title+' '+$hash)
Write-Output "TidalBarrier installed. SHA-256 $hash"
