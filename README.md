# Deskline-AI

Turn a **Poly VVX 250** into a local voice assistant for Windows. Dial **101** to ask a question, open an app, or schedule a callback. The handset is extension **100**. No paid subscription, cloud AI account, or phone service is required.

> **Hardware tested** — The handset acquired a lease, fetched its settings, registered, and exchanged audio on calls in both directions. Recognition varies with background noise. Wait for the greeting to finish and speak one request at a time.

## What a call sounds like

> **You** ? Why is the sky blue?
> **Deskline** ? Air molecules scatter blue light more strongly than red light, so blue reaches you from all over the sky.
> **You** ? Then why do sunsets look red?

This example illustrates a follow-up. Deskline keeps the last six question-and-answer pairs in memory for the current call. It starts speaking as the model generates its answer. Time, notes, and other built-in tools skip the language model.

## Connect the phone

```text
Windows PC  ──  dedicated USB Ethernet adapter  ──  Ethernet cable  ──  VVX 250 LAN
```

1. Reserve a USB Ethernet adapter for the phone. Keep the PC on Wi-Fi for setup downloads.
2. Connect the cable to the phone's **LAN** port. Leave the **PC** passthrough port empty.
3. Power the phone with a compatible power supply or a PoE injector. A typical USB Ethernet adapter supplies data only.

**Keep this link isolated.** Deskline runs a DHCP server. Never connect the phone adapter to a router, shared switch, or office network. Leave network bridging and Internet Connection Sharing off.

## Set up Windows

Open a regular PowerShell window in the repository folder. Check which adapter is dedicated to the phone.

```powershell
Get-NetAdapter | Format-Table Name, InterfaceDescription, Status
```

The current [network script](network.ps1) expects an adapter named `Ethernet` with the description `Realtek USB FE Family Controller`. If yours differs, review the adapter selection in the script before proceeding. The adapter should start with IPv4 DHCP enabled and the subnet `192.168.247.0/24` must be unused.

Run setup once from the repository folder. Approve the Windows administrator prompt for network configuration. Everyday calls run as your regular account.

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Setup needs internet access for dependencies and models. The network script assigns `192.168.247.1/24` to the dedicated adapter and adds Windows Firewall rules for the phone link.

## Make the first call

1. If Deskline is not already running, launch `.\start.cmd` from the repository folder. The Windows Startup shortcut launches it at sign-in.
2. Restart the phone with Deskline running. It should receive `192.168.247.2` and load the **Deskline** line configuration.
3. Pick up the handset, dial **101**, and wait for the greeting. Say **“What time is it?”** and pause.
4. Hang up. To test the other direction, run `.\call.cmd` on the PC and answer the handset.

Keep Windows awake and Deskline running for incoming calls and scheduled callbacks.

| Try saying | Expected result |
| --- | --- |
| “What time is it?” | Reads the PC's local time |
| “Open Calculator” or “Open Notepad” | Launches the app on the PC |
| “Call me in ten seconds to check the oven” | Rings extension 100 and reads the reminder |
| “Why is the sky blue?” | Generates a short spoken answer |

Use seconds, minutes, or hours up to **24 hours**. Numbers above twenty must transcribe as digits. After you hear the confirmation, hang up. If a call is still active when a reminder comes due, Deskline waits until the line is free. Pending reminders live in memory and expire when Deskline exits. Only the built-in commands can perform actions. The language model handles general questions and can make mistakes.

## How it works

The Windows build uses Python 3.11, a CPU-only model server, and Windows speech synthesis. The model and recognition weights total about 2.65 GB. Allow several additional gigabytes for the runtime and installer. The model has no live web access. It can explain topics and help draft plans, but it can make factual errors.

Voice commands are matched against [a fixed set of actions](actions.py). The model cannot run a shell, delete files, or grant itself administrator privileges. Anyone who can use the handset can hear saved notes. Notes stay on disk until you remove them.

| Component | Role |
| --- | --- |
| [Provisioning](provision.py) | DHCP assigns the phone address and advertises the HTTP configuration server |
| [Phone line](sip.py) | SIP handles one call at a time. RTP carries 8 kHz G.711 μ-law audio |
| [Voice processing](voice.py) | Whisper base.en recognizes English speech locally. Windows SAPI speaks the reply |
| Local model | llama.cpp serves [Qwen3 4B Instruct 2507](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF) (Q4_K_M) on `127.0.0.1:8178` |
| [Deskline](deskline.py) | Coordinates the phone line, voice processing, and callbacks |

### Privacy and limits

Speech recognition, text generation, and speech synthesis run on the PC. The phone link uses unencrypted HTTP, SIP, and RTP. Anyone with access to the handset can trigger the supported commands. Use one trusted phone on the dedicated cable and treat diagnostic output as private.

Deskline only connects the handset and PC. It cannot call public numbers or emergency services. Use a separate phone for those calls.

## Check the installation

With Deskline running, use these PowerShell commands from the project folder.

```powershell
.\.local\env\Scripts\python.exe test_deskline.py
Get-Content .\.local\calls.log -Tail 20 -Wait
```

The tests use synthetic speech encoded like a phone call. They check callbacks, application selection, and parts of SIP and DHCP. For two extra conversation tests, set `$env:DESKLINE_MODEL_TESTS = '1'` before running the suite while the phone is idle. The model handles one request at a time. App launches are mocked. The second command follows live call events. Press Ctrl+C to stop watching.

A healthy call shows `Audio connected`, `Handset audio received`, and `Speaking`. The reply timer measures processing after speech detection. It excludes the pause that marks the end of your sentence. Logs stay in `.local` and can include network addresses and device identifiers.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Adapter shows `Disconnected` | Check phone power, the LAN port, and the cable. With a PoE injector, connect its powered output to the phone. |
| Setup rejects the adapter or subnet | Inspect `Get-NetAdapter` and `Get-NetIPConfiguration`. Confirm the dedicated adapter and check for a VPN or network already using `192.168.247.0/24`. |
| Phone has no address | Start Deskline before rebooting the phone. Check that the phone uses DHCP and that UDP 67 is available on the PC. |
| Phone has an address but no Deskline line | Confirm the phone has `192.168.247.2`. Check for HTTP requests for the phone's configuration and `deskline.cfg` on TCP 8088. |
| Handset never rings | Check that Do Not Disturb is off and the handset is on the cradle. SIP response 486 means the phone reported busy. |
| Dialing 101 fails or audio is silent | Check SIP registration on UDP 5060, RTP on UDP 18000, and support for PCMU. Keep the firewall enabled and inspect the **Deskline dedicated phone** rules. |
| Time works but general questions fail | Check that llama.cpp is running with `Test-NetConnection 127.0.0.1 -Port 8178`. The time command bypasses the model. |

### Restore the adapter

Stop Deskline and disconnect the handset. In an elevated PowerShell window, run the following from the repository folder to remove Deskline's firewall rules and restore IPv4 DHCP on the dedicated adapter.

```powershell
powershell -ExecutionPolicy Bypass -File .\network.ps1 -Undo
```

This only reverses network setup. To disable automatic launch, open `shell:startup` from **Win + R** and remove the Deskline shortcut.
