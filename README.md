# Deskline-AI

Turn a **Poly VVX 250** into a local voice assistant for Windows. Dial **101** to ask a question, open an app, or schedule a callback. The handset is extension **100**. No paid subscription, cloud AI account, or phone service is required.

> **Hardware tested** — The handset acquired a lease, fetched its settings, registered, and exchanged audio on calls in both directions. Recognition varies with background noise. Speak naturally and pause at the end of a request. To interrupt a reply, start talking or say **stop**. Neural speech and interruption have been tested with simulated phone audio.

## What a call sounds like

> **You** — Why is the sky blue?
>
> **Deskline** — Air molecules scatter blue light more strongly than red light, so blue reaches you from all over the sky.
>
> **You** — Then why do sunsets look red?

This example illustrates a follow-up. Deskline keeps the last six question-and-answer pairs in memory for the current call. It starts speaking as the model generates its answer. Time, notes, and other built-in tools skip the language model.

### Interrupt a reply

Start your next question while Deskline is speaking. Try "Wait, what time is it?" or say "Stop talking" to leave the line open in silence. "Hold on" and "That's enough" also stop the reply. Ask "Say that again" to repeat the last completed answer.

Deskline holds playback briefly when it detects speech, keeps the beginning of your question and discards the old audio once it confirms you are talking. It checks for echoes against the last 400 milliseconds of playback. Background voices can still interrupt. Stopping speech cannot undo a completed action or cancel an existing reminder.

### Ending a call

Say **hang up**, **end this call** or **goodbye**. Deskline says goodbye and disconnects the call. Replace the receiver if you picked it up. In focus mode say **Deskline, hang up**.

### The phone screen

The VVX 250 configuration requests a [320 by 240 wallpaper](deskline.jpg), a Leon line label, teal soft keys and a Deskline shortcut for extension 101. The phone downloads a 24-bit bitmap from the second image slot. The JPEG is a preview. A successful download in the provisioning log confirms delivery only. Check the Lines screen on the handset to verify the result. [screen.ps1](screen.ps1) rebuilds the wallpaper. The provisioning server serves the image only to the handset. To request a configuration refresh while idle, create an empty .local/refresh-screen file. The phone may restart to apply changes. Dialing 101 still works without the soft key.

### T3 Code

Use **open T3 Code** or **check T3 status** with the T3 desktop app running and its CLI installed. Deskline targets this repository. **Ask T3 Code to run the tests** starts a new coding task after desktop review. **T3 Code, follow up with fix the failing test** continues the last phone-created task. The CLI receives the approved prompt on standard input. Deskline speaks status and keeps raw thread output off the phone.

T3 uses the project's configured provider and permissions. This can send data to a cloud provider, consume credits and modify files. Offline mode prevents submitting prompts. The local assistant and ordinary phone calls work without T3.

### Alarms and answering callbacks

Try **set an alarm for seven thirty AM**, **wake me up tomorrow at eight AM**, or **set an alarm in ten minutes to check the oven**. Deskline uses the same time zone as the spoken clock. Give AM or PM for clock times. The next occurrence is used unless you specify today or tomorrow. Ask **list my alarms**, **cancel the next alarm** or **cancel all alarms**.

On outgoing calls Deskline asks **Hello, Leon. Are you there?** Say **hello**, **yes** or **I'm here** to hear the reason. It asks once more after eight seconds of silence and hangs up after about 30 seconds without an acknowledgment. Anyone who answers can acknowledge. There is no automatic redial. Say **snooze for five minutes** after hearing an alarm and hang up. Alarms are one-time calls. They wait for a free line and clear when Deskline stops. Keep the laptop awake.

### Talking in a busy room

Deskline listens while you talk and checks in once after a pause. It uses voice activity, echo checks, and a local comparison against a longer speech sample from the current call. The sample features are discarded at hang-up. Short requests, similar voices, or overlapping speakers can still confuse it.

- Say **Deskline** before a request to get its attention and reset the speaker match.
- Say **turn on focus mode** to require that name for requests on this call. You can still say **stop**.
- Say **Deskline, turn off focus mode** to go back to ordinary conversation.

### Make it yours

| Say this on 101 | What happens |
| --- | --- |
| Use the natural voice | Uses the default local Kokoro 82M voice. Deskline warms it up at startup. |
| Use the fast voice | Selects Piper for quicker replies. |
| Be more concise | Changes the conversation style. Friendly, witty and detailed are also available. |
| Remember that I have school at eight | Saves a fact across calls. Ask "What do you remember about me?" |
| Forget the last memory | Removes the most recent fact. "Clear my memories" removes all saved facts. |
| What did we talk about yesterday? | Recaps up to three recent topics if question logging is enabled and the entries are still available. |
| Check CPU usage | Follow up with "What's taking so much of it?" to hear the busiest apps. |
| Why is my laptop slow? | Samples CPU, memory and the top processes. Closing an app requires review. |

Voice, style and up to twelve explicit facts live in the local SQLite file `.local/personal.sqlite3`. The six newest facts go to the local chat model. Notes are separate. Anyone using the phone can ask for saved facts, so keep private credentials out of memory. Clearing facts leaves notes, preferences and the optional recent question log alone.

### Give Deskline a task

- **Research how solar panels work and call me back.** Hang up after confirmation. Search runs in the background and Deskline calls this handset with the result. Search keywords go to the web. The AI runs locally.
- **Call me tomorrow morning at 9 with the weather and news.** The default is 8 AM in the laptop's timezone. Keep Deskline and the laptop running. It fetches fresh information when the briefing is due.
- **Summarize the latest PDF in Downloads.** Reads up to five pages and 4,500 characters locally. Files must have selectable text, be unlocked and fit within 10 MB. "Find the PDF I downloaded yesterday and summarize it" checks modification dates among the 100 most recent PDFs.
- **Build a website for a neighborhood bakery and call me when done.** Writes a new single-page HTML draft under Documents/Deskline. Nothing is published.

One background task runs at a time. Say **cancel background task** while it runs, or **cancel all reminders** to stop the task and clear queued calls. Restarting or entering quiet mode clears pending work. Existing files stay on disk.

## Quiet mode

Run [quiet.cmd](quiet.cmd) to stop the calling service and discard pending callbacks. Quiet mode survives sign-in, reboots, and normal startup. No new Deskline calls can ring the handset while it is active. The network and local model can remain available.

Run [wake.cmd](wake.cmd) when you want to use the phone again. It restores calling without placing a test call, replaying old reminders, or changing the Windows speaker volume. The handset may take a moment to register.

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
| Give me a briefing | Reads the time, battery, weather and task list |
| What is the weather? / How about tomorrow? | Gives a forecast for the saved city |
| Set my weather city to Seattle Washington | Saves a default location on this PC |
| Look up how solar panels work | Reads a search snippet and identifies its source |
| Latest news about space | Reads up to three recent headlines |
| Check my timer / Cancel the next reminder | Checks remaining time or removes one callback |
| Add water plants to my task list | Saves a task across calls and restarts |
| Read my tasks / Mark task one as done | Lists the first five tasks or completes one |
| Take a note buy milk / Read my notes | Saves a note or reads the last three |
| How much battery is left? | Reads battery level and power status |
| What is twelve times seven? | Computes a two-number expression locally |
| “Why is the sky blue?” | Generates a short spoken answer |

Use seconds, minutes, or hours up to **24 hours**. Use a single unit, such as ninety minutes. Say **cancel all reminders** to clear the queue. After you hear the confirmation, hang up. If a call is still active when a reminder comes due, Deskline waits until the line is free. Pending reminders live in memory and expire when Deskline exits. Only the built-in commands can perform actions. The language model handles general questions and can make mistakes.

## How it works

The Windows build uses Python 3.11, a CPU-only model server, and Piper neural speech. The three models total about 3.05 GB. Allow several additional gigabytes for the runtime and installer. The local model answers general questions. Separate tools fetch current information when requested.

Simple tasks use [built-in commands](actions.py). The [local agent](agent.py) handles explicit shell and web requests. Notes stay on disk until you remove them.

### Local agent and web search

| Say this on 101 | What happens |
| --- | --- |
| PowerShell, list installed apps | Qwen drafts a PowerShell command for desktop review |
| Command prompt, list installed apps | Drafts a CMD task for review |
| Agent, check how much space my project uses | Reviews up to three steps together and stops on the first error |
| Search the web for how solar panels work | Summarizes snippets from up to three different sites and names the sources |

The phone and CLI use the same local Qwen server. This is a lightweight Python harness. It does not require OpenCode or a cloud account. From PowerShell in the repo, with Deskline running, try these commands.

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\deskline.ps1 ask "Explain DNS briefly"
powershell -NoProfile -ExecutionPolicy Bypass -File .\deskline.ps1 search "how do solar panels work"
powershell -NoProfile -ExecutionPolicy Bypass -File .\deskline.ps1 agent "show the largest files here"
powershell -NoProfile -ExecutionPolicy Bypass -File .\deskline.ps1 ps "Get-Process | Select-Object -First 5"
powershell -NoProfile -ExecutionPolicy Bypass -File .\deskline.ps1 cmd "ver"
~~~

Deskline says "Getting that" while it works and speaks a short result. Both streamed replies and handset playback check for command syntax.

**Try a conversation on 101.** These checks run locally without a desktop prompt.

| Ask | Follow up on the same call |
| --- | --- |
| Show me the five largest files | Where is the second one? |
| How much space do they take up? | What about Downloads? |
| Check my CPU and RAM | What's using my memory? |
| How fast is my laptop? | Say that again |

File searches read names, sizes and modification times in Downloads, Documents, Desktop, Videos, Pictures and Music under your user folder. They skip hidden items, system files and links. Searches return up to ten results and stop after 40,000 entries or about four seconds. Deskline flags incomplete results. Anyone using the handset can hear file names. The selection expires when the call ends.

For questions like "Why is my laptop slow?" the local model can select up to three read-only checks from a fixed list. Deskline reads the measurements from Windows. For other computer tasks, it can draft a shell plan.

**Review a shell task once.** The desktop window shows the entire plan before anything runs. Run task authorizes only the displayed steps, in order. Closing, rejecting or ignoring the window for 60 seconds skips the whole task. A spoken yes cannot approve execution. The ps and cmd modes submit one typed command for review. Agent mode plans up to three commands and never adds new ones after approval.

Commands run with the privileges of the account running Deskline. Start it as a normal user. A command can modify files, start programs or send data over the network. Only approve commands you understand. Shell output is passed to the local model for agent tasks and may be read back to the caller. Avoid sensitive information. Each step starts a fresh shell in the project directory with a 60-second timeout and a 4 MB output cutoff. Interactive prompts are unsupported. Interrupting cannot undo completed changes.

| Component | Role |
| --- | --- |
| [Provisioning](provision.py) | DHCP assigns the phone address and advertises the HTTP configuration server |
| [Phone line](sip.py) | SIP handles one call at a time. RTP carries 8 kHz G.711 μ-law audio |
| [Voice processing](voice.py) | Whisper small.en recognizes English speech locally. [Piper Lessac medium](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/lessac/medium) is the fallback when the default Kokoro voice is unavailable |
| Local model | llama.cpp serves [Qwen3 4B Instruct 2507](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF) (Q4_K_M) on `127.0.0.1:8178` |
| [Deskline](deskline.py) | Coordinates the phone line, voice processing, and callbacks |

### Online tools and privacy

[Online tools](online.py) use free endpoints and require no API keys. Asking whether the laptop is online contacts Microsoft's connectivity test. Weather requests send a place name and coordinates to [Open-Meteo](https://open-meteo.com/). Forecasts can be reused for up to five minutes. News topics go to Google News. Explicit web searches send keywords to DuckDuckGo and may fall back to Wikipedia. Results can be incomplete, stale, or unavailable. Deskline summarizes results locally. Search results cannot directly trigger shell commands.

For offline use after installation, create an empty `.local/offline` file. Remove that file to re-enable network lookups. Core voice commands and local conversation work without internet. Notes, task lists and the weather city are plain text in the ignored `.local` directory.

### Optional speech diagnostics

To see what the recognizer heard, create an empty .local/log-questions file. Deskline keeps up to 30 recent requests, their routing categories and recognition times in .local/questions.jsonl. During operation it prunes entries older than 24 hours on writes and idle maintenance. It does not save recordings. Text may contain personal information even with filtering. Remove both files to disable logging and clear history immediately.

### Phone access

Speech recognition, text generation, and speech synthesis run on the PC. The phone link uses unencrypted HTTP, SIP, and RTP. Anyone with access to the handset can trigger the supported commands. Use one trusted phone on the dedicated cable and treat diagnostic output as private.

Deskline only connects the handset and PC. It cannot call public numbers or emergency services. Use a separate phone for those calls.

## Check the installation

With Deskline running, use these PowerShell commands from the project folder.

```powershell
.\.local\env\Scripts\python.exe -m unittest discover
Get-Content .\.local\calls.log -Tail 20 -Wait
```

Tests run in memory with synthetic phone audio and simulated SIP sockets. They do not call your handset or play anything on the PC. They check callbacks, application selection, and parts of SIP and DHCP. For two extra conversation tests, set `$env:DESKLINE_MODEL_TESTS = '1'` before running the suite while the phone is idle. The model handles one request at a time. App launches are mocked. The second command follows live call events. Press Ctrl+C to stop watching.

A healthy call shows `Audio connected`, `Handset audio received`, and `Speaking`. The reply timer measures processing after speech detection. It excludes the pause that marks the end of your sentence. Logs stay in `.local` and can include network addresses and device identifiers.

### Silent call test

Run [check_loopback.py](check_loopback.py) from the repo folder with the installed Python environment. It works in quiet mode. Leave the handset alone.

~~~powershell
.\.local\env\Scripts\python.exe check_loopback.py
~~~

The diagnostic registers a simulated phone on Windows loopback, dials the assistant, sends a spoken ten-second reminder, hangs up and answers the callback. It verifies the received speech and packet sequence. Its process blocks non-loopback socket destinations and application launches. The line log refers to a simulated handset. No sound device is used. Allow about 20 seconds and keep loopback UDP ports 5060 and 18000 available.

For a longer silent test, use these commands separately.

~~~powershell
.\.local\env\Scripts\python.exe check_loopback.py --interrupt --files
.\.local\env\Scripts\python.exe check_speech.py --seconds 120
~~~

The first test interrupts a live reply with a quiet math question, verifies the replacement answer, then checks temporary files and spoken follow-ups. The second varies noise and volume on synthetic phone audio, checks which tool handled each request and tests the speech sent for synthesis. It exits with an error on a missed turn, wrong tool, unexpected result or detected command.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Adapter shows `Disconnected` | Check phone power, the LAN port, and the cable. With a PoE injector, connect its powered output to the phone. |
| Setup rejects the adapter or subnet | Inspect `Get-NetAdapter` and `Get-NetIPConfiguration`. Confirm the dedicated adapter and check for a VPN or network already using `192.168.247.0/24`. |
| Phone has no address | Start Deskline before rebooting the phone. Check that the phone uses DHCP and that UDP 67 is available on the PC. |
| Phone has an address but no Deskline line | Confirm the phone has `192.168.247.2`. Check for HTTP requests for the phone's configuration and `deskline.cfg` on TCP 8088. |
| Quiet mode appears at startup | Use [wake.cmd](wake.cmd) only when you want calls enabled again. |
| Ringer too loud | Leave the handset on its cradle and press the volume minus key. During a call the key adjusts listening volume instead. |
| Handset never rings | Check that Do Not Disturb is off and the handset is on the cradle. SIP response 486 means the phone reported busy. |
| Dialing 101 fails or audio is silent | Check SIP registration on UDP 5060, RTP on UDP 18000, and support for PCMU. Keep the firewall enabled and inspect the **Deskline dedicated phone** rules. |
| Time works but general questions fail | Check that llama.cpp is running with `Test-NetConnection 127.0.0.1 -Port 8178`. The time command bypasses the model. |

### Restore the adapter

Stop Deskline and disconnect the handset. In an elevated PowerShell window, run the following from the repository folder to remove Deskline's firewall rules and restore IPv4 DHCP on the dedicated adapter.

```powershell
powershell -ExecutionPolicy Bypass -File .\network.ps1 -Undo
```

This only reverses network setup. To disable automatic launch, open `shell:startup` from **Win + R** and remove the Deskline shortcut.
