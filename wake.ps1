$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$startup = Join-Path ([Environment]::GetFolderPath('Startup')) 'Deskline.lnk'
if ((Test-Path .local/Deskline-paused.lnk) -and !(Test-Path -LiteralPath $startup)) {
    Move-Item -LiteralPath .local/Deskline-paused.lnk -Destination $startup
}
if (Test-Path .local/ring) { Remove-Item -LiteralPath .local/ring }
if (Test-Path .local/quiet) { Remove-Item -LiteralPath .local/quiet }
& .\start.ps1
