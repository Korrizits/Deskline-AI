$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = "$PSScriptRoot\.local\env\Scripts\python.exe"
if (!(Test-Path $python)) { throw 'Run setup.ps1 first' }
function Start-Component($Exe, $Arguments, $Log) {
    $p = Start-Process -FilePath $Exe -ArgumentList $Arguments -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardError "$PSScriptRoot\.local\$Log.err" -RedirectStandardOutput "$PSScriptRoot\.local\$Log.log"
    Start-Sleep -Seconds 2
    if ($p.HasExited) { throw (Get-Content ".local\$Log.err" -Raw) }
}
if (!(Get-NetTCPConnection -LocalPort 8177 -State Listen -ErrorAction SilentlyContinue)) {
    Start-Component '.local\llama\llama-server.exe' '-m .local/model.gguf -c 2048 -t 6 -np 1 --host 127.0.0.1 --port 8177 --reasoning off' 'model'
}
for ($i=0; $i -lt 60; $i++) {
    if (Get-NetIPAddress -IPAddress 192.168.247.1 -AddressState Preferred -ErrorAction SilentlyContinue) { break }
    Start-Sleep 2
}
if ($i -eq 60) { throw 'Check Ethernet and run start.cmd when the phone is connected.' }
if (!(Get-NetUDPEndpoint -LocalPort 67 -ErrorAction SilentlyContinue)) {
    Start-Component $python '-u provision.py' 'dhcp'
}
if (!(Get-NetUDPEndpoint -LocalAddress 192.168.247.1 -LocalPort 5060 -ErrorAction SilentlyContinue)) {
    Start-Component $python '-u deskline.py' 'calls'
}
Write-Host 'Deskline started. Dial 101 or run call.cmd.'
