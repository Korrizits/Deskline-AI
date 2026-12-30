$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force .local | Out-Null
function Get-Asset($Url, $Destination, $Hash) {
    if (!(Test-Path $Destination) -or (Get-FileHash $Destination).Hash -ne $Hash) {
        curl.exe -fLSs --retry 4 $Url -o "$Destination.part"
        if ($LASTEXITCODE -or (Get-FileHash "$Destination.part").Hash -ne $Hash) { throw "Failed verification for $Destination" }
        Move-Item -LiteralPath "$Destination.part" -Destination $Destination -Force
    }
}
if (!(Test-Path .local\uv.exe)) {
    curl.exe -fsSL https://astral.sh/uv/install.ps1 -o .local\uv.ps1
    if ($LASTEXITCODE) { throw 'uv download failed' }
    $env:UV_UNMANAGED_INSTALL = "$PSScriptRoot\.local"
    & .local\uv.ps1
}
$python = '.local\env\Scripts\python.exe'
if (!(Test-Path $python)) {
    & .local\uv.exe venv --python 3.11 .local\env
    if ($LASTEXITCODE) { throw 'Python setup failed' }
}
& .local\uv.exe pip install --python $python vosk==0.3.45 pywin32==312 ifaddr==0.2.0 msvc-runtime==14.44.35112
if ($LASTEXITCODE) { throw 'Python package setup failed' }
Get-Asset https://github.com/ggml-org/llama.cpp/releases/download/b13810/llama-b13810-bin-win-cpu-x64.zip .local/llama.zip 569042E4175C4C478A426AED1D6493C658FE41AE4217B60791125D998FAA8E88
Get-Asset https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip .local/speech.zip 30F26242C4EB449F948E42CB302DD7A686CB29A3423A8367F99FF41780942498
Get-Asset https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q8_0.gguf .local/model.gguf 9465E63A22ADD5354D9BB4B99E90117043C7124007664907259BD16D043BB031
if (!(Test-Path .local/llama/llama-server.exe)) {
    Expand-Archive .local/llama.zip .local/llama -Force
}
Get-ChildItem .local/env -Recurse -Filter '*140*.dll' | Where-Object { !(Test-Path (Join-Path '.local/llama' $_.Name)) } | Copy-Item -Destination .local/llama
if (!(Test-Path .local/vosk-model-small-en-us-0.15/am/final.mdl)) {
    Expand-Archive .local/speech.zip .local -Force
}
if (!(Get-NetIPAddress -InterfaceAlias Ethernet -IPAddress 192.168.247.1 -ErrorAction SilentlyContinue)) {
    $network = Start-Process powershell.exe -Verb RunAs -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File ""$PSScriptRoot\network.ps1""" -Wait -PassThru
    if ($network.ExitCode) { throw 'Network setup failed. Review adapter selection in network.ps1.' }
}
$startup = [Environment]::GetFolderPath('Startup')
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut("$startup\Deskline.lnk")
$shortcut.TargetPath = "$PSScriptRoot\start.cmd"
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.WindowStyle = 7
$shortcut.Save()
& .\start.ps1
