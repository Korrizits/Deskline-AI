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
& .local\uv.exe pip install --python $python sherpa-onnx==2.0.4 pypdf==7.4.2 psutil==7.2.2 tzdata==2026.6 requests==2.34.2 beautifulsoup4==4.15.0 faster-whisper==1.2.1 piper-tts==1.9.3 webrtcvad-wheels==2.0.14.post1 ifaddr==0.2.0 msvc-runtime==14.44.35112
if ($LASTEXITCODE) { throw 'Python package setup failed' }
Get-Asset https://github.com/ggml-org/llama.cpp/releases/download/b13810/llama-b13810-bin-win-cpu-x64.zip .local/llama.zip 569042E4175C4C478A426AED1D6493C658FE41AE4217B60791125D998FAA8E88
$voiceUrl = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx'
Get-Asset $voiceUrl .local/voice.onnx 5EFE09E69902187827AF646E1A6E9D269DEE769F9877D17B16B1B46EEAAF019F
Get-Asset "$voiceUrl.json" .local/voice.onnx.json EFE19C417BED055F2D69908248C6BA650FA135BC868B0E6ABB3DA181DAB690A0
Get-Asset https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx .local/speaker.onnx 98DAF9BCF1C8ABF3DB374FEC4C27A5EDA7C58705BB3F180D057B085A72A88BB5
Get-Asset https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-int8-multi-lang-v1_0.tar.bz2 .local/kokoro.tar.bz2 986F8279096A8FEEBA7DEBBB229C9D878CB52CAED46AD53279B2A0557BF121D7
if (!(Test-Path .local/kokoro-int8-multi-lang-v1_0/voices.bin)) {
    & $python -c "import tarfile;tarfile.open('.local/kokoro.tar.bz2').extractall('.local',filter='data')"
    if ($LASTEXITCODE) { throw 'Kokoro extraction failed' }
}
Get-Asset https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/main/Qwen3-4B-Instruct-2507-Q4_K_M.gguf .local/smart.gguf 3605803B982CB64AEAD44F6C1B2AE36E3ACDB41D8E46C8A94C6533BC4C67E597
if (!(Test-Path .local/llama/llama-server.exe)) {
    Expand-Archive .local/llama.zip .local/llama -Force
}
Get-ChildItem .local/env -Recurse -Filter '*140*.dll' | Where-Object { !(Test-Path (Join-Path '.local/llama' $_.Name)) } | Copy-Item -Destination .local/llama
New-Item -ItemType Directory -Force .local/small.en | Out-Null
$assets = @{
    'config.json' = '666A9605530AC1F61FA8177F3702B4DACEC9966749E42610839FCC32661D5FAE'
    'model.bin' = '62B2A45B05EE59ACB4A5341B33EE35E041395D378D418A18ACFE4C9E768EE37A'
    'tokenizer.json' = '929C5252409436DCE1B38A75D1ABBCB5E132D170D8E324E4E04ED915FA2D22DF'
    'vocabulary.txt' = 'FF77588746D3A2595D32AB5B69FFD7B95CE2441AC57533CB66FC3EB575A115CF'
}
foreach ($asset in $assets.Keys) {
    Get-Asset "https://huggingface.co/Systran/faster-whisper-small.en/resolve/main/$asset" ".local/small.en/$asset" $assets[$asset]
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
