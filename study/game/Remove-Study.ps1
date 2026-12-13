# Remove only the two files installed by Start-Study, after a verified shutdown.
$ErrorActionPreference = 'Stop'
if (Get-Process -Name Cities -ErrorAction SilentlyContinue) {throw 'Wait for Cities to close.'}
$base = (Resolve-Path (Join-Path $env:LOCALAPPDATA 'Colossal Order\Cities_Skylines\Addons\Mods')).Path
$dir = Join-Path $base 'TidalStudy'
if (!(Test-Path -LiteralPath $dir)) {Write-Output 'TidalStudy is absent.'; return}
$folder = Get-Item -LiteralPath $dir
if ($folder.Parent.FullName -ne $base -or $folder.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)) {
    throw 'Unexpected mod directory'
}
$files = @(Get-ChildItem -LiteralPath $dir -Force)
$marker = Join-Path $dir 'tidal-local.txt'
$mod = Join-Path $dir 'TidalStudy.dll'
$compiled = Join-Path $PSScriptRoot '..\..\build\study\TidalStudy.dll'
if ($files.Count -ne 2 -or @( $files | Where-Object { $_.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) } ).Count -or
    (Get-Content -Raw -LiteralPath $marker).Trim() -ne 'Tidal study runner' -or
    (Get-FileHash -LiteralPath $mod).Hash -ne (Get-FileHash -LiteralPath $compiled).Hash) {
    throw 'Content mismatch. Retain this directory for review.'
}
Remove-Item -LiteralPath $mod
Remove-Item -LiteralPath $marker
if (@(Get-ChildItem -LiteralPath $dir -Force).Count -eq 0) {Remove-Item -LiteralPath $dir}
if (Test-Path -LiteralPath $dir) {throw 'Check remaining files'}
Write-Output 'Study mod removed.'
