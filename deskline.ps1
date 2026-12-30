$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.local\env\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Run setup.ps1 first.' }
& $python (Join-Path $PSScriptRoot 'agent.py') @args
exit $LASTEXITCODE
