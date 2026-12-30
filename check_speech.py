"""Exercise the speech stack with varied synthetic G.711 turns. No real phone or shell."""

import argparse
from collections import Counter
import contextlib
import io
import json
from pathlib import Path
import random
import statistics
import struct
import sys
import tempfile
import time
from unittest.mock import patch

from check_loopback import only_loopback


def run(seconds):
    import audioop
    import numpy as np
    import deskline
    import file_tools
    import voice
    import spoken

    cases = [
        ("Show me the five largest files.", "files", "largest"),
        ("Where is the second one?", "files", "number"),
        ("How much space do they take up?", "files", "together"),
        ("Can you check RAM usage?", "local command", "memory"),
        ("What is my CPU usage?", "local command", "cpu"),
        ("Show me the biggest files in Downloads.", "files", "downloads"),
        ("What about Documents?", "files", "documents"),
        ("What's using my memory?", "system status", "users"),
        ("How long has my computer been on?", "system status", "running"),
        ("Check my Windows version.", "local command", "windows"),
        ("What is the weather?", "weather", "degrees"),
        ("Remind me in ten minutes to check the oven.", "local command", "oven"),
        ("What time is it?", "local command", "it"),
        ("What can you do?", "local command", "briefing"),
    ]
    rng = np.random.default_rng(155)
    params = random.Random(155)
    start = time.monotonic()
    counts = Counter()
    durations = []

    def hidden(*args, **kwargs):
        return "Tool not available in this simulation."

    with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
        folder = Path(tmp)
        for scope in ("Downloads", "Documents"):
            root = folder / scope
            root.mkdir()
            for i in range(1, 7):
                (root / f"sample {i}.txt").write_bytes(b"x" * i * 100)
        stack.enter_context(
            patch.object(
                file_tools, "roots", lambda scope: [folder / scope.title()] if scope else [folder]
            )
        )
        stack.enter_context(patch("voice.generate", side_effect=hidden))
        stack.enter_context(patch("agent.terminal", side_effect=hidden))
        stack.enter_context(patch("agent.research", side_effect=hidden))
        stack.enter_context(
            patch("online.weather", return_value="In town, it's 62 degrees. High of 70.")
        )
        stack.enter_context(patch("online.fetch", side_effect=RuntimeError("No internet")))
        stack.enter_context(patch("actions.NOTES", folder / "notes"))
        stack.enter_context(patch("actions.TASKS", folder / "tasks"))
        stack.enter_context(patch("deskline.socket.socket"))
        original = voice.recognize
        observed = {}

        def capture(audio):
            observed["heard"] = original(audio)
            return observed["heard"]

        stack.enter_context(patch.object(voice, "recognize", side_effect=capture))

        def observe(text, route, elapsed):
            observed["route"] = route

        stack.enter_context(patch("diagnostics.record", side_effect=observe))
        media = deskline.Media()
        turn = 0
        while turn < len(cases) or time.monotonic() - start < seconds:
            index = turn % len(cases)
            if not index:
                media.stop()
                media.peer = (deskline.PHONE, 2222)
                media.first = False
                deskline.schedule = deskline.Reminders()
            phrase, route, word = cases[index]
            observed.clear()
            volume = params.choice((0.45, 0.8, 1.0))
            noise = params.choice((0, 18, 40))
            voice.settings = voice.SynthesisConfig(
                length_scale=params.choice((0.90, 1.0, 1.1)), noise_scale=0.45, noise_w_scale=0.5
            )
            wave = voice.speak(phrase)
            pcm = np.frombuffer(audioop.ulaw2lin(wave, 2), dtype=np.int16)
            noisy = np.clip(pcm * volume + rng.normal(0, noise, len(pcm)), -32768, 32767).astype(
                np.int16
            )
            data = audioop.lin2ulaw(noisy.tobytes(), 2) + b"\xff" * 4800
            media.busy = False
            media.output = b""
            tick = time.monotonic()
            for seq, offset in enumerate(range(0, len(data), 160)):
                frame = struct.pack("!BBHII", 128, 0, seq, offset, 11) + data[
                    offset : offset + 160
                ].ljust(160, b"\xff")
                media.sock.recvfrom.return_value = (frame, media.peer)
                media.receive()
                time.sleep(max(0, tick + (seq + 1) * 0.02 - time.monotonic()))
            media.sock.reset_mock()
            began = time.monotonic()
            output = []
            failure = ""
            if deskline.jobs.empty():
                failure = "endpoint"
            else:
                job = deskline.jobs.get_nowait()
                with (
                    patch.object(
                        voice,
                        "speech_chunks",
                        side_effect=record_speech(output, voice.speech_chunks),
                    ),
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    deskline.process_turn(voice, media, *job, log_questions=True)
                while not deskline.results.empty():
                    deskline.results.get_nowait()
                if observed.get("route") != route:
                    failure = "route"
                elif word not in " ".join(output).lower():
                    failure = "result"
                if any(spoken.is_code(part) for part in output):
                    failure = "command leak"
            durations.append(time.monotonic() - began)
            counts[failure or "pass"] += 1
            turn += 1
            if failure:
                print(
                    json.dumps(dict(turn=turn, failure=failure, expected=phrase, **observed)),
                    flush=True,
                )
            if turn % len(cases) == 0:
                print(
                    "Cycle",
                    turn // len(cases),
                    dict(counts),
                    "median",
                    round(statistics.median(durations), 3),
                    flush=True,
                )
    print("Summary", dict(counts), "elapsed", round(time.monotonic() - start, 1), flush=True)
    return int(any(count for label, count in counts.items() if label != "pass"))


def record_speech(output, fn):
    def capture(text):
        output.append(text)
        return fn(text)

    return capture


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=0)
    args = parser.parse_args()
    sys.addaudithook(only_loopback)
    sys.exit(run(args.seconds))
