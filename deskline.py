import audioop
import diagnostics
from file_tools import CallHistory
from spoken import SpeechGate
import webrtcvad
from collections import deque
from reminders import Reminders
import queue
import random
import select
import socket
import struct
import threading
import time
import traceback
from pathlib import Path
from sip import Line, HOST, PHONE

jobs = queue.Queue()
results = queue.Queue()
schedule = Reminders()
trigger = Path(".local/ring")
quiet = Path(__file__).resolve().parent / ".local" / "quiet"


def process_turn(voice, media, epoch, prompt, audio, history, *, log_questions=False):
    """Synthesize a turn incrementally. Only its original call may consume the audio."""
    started = time.monotonic()
    first_chunk = True
    playback = SpeechGate()

    def cancelled():
        return epoch != media.epoch

    def deliver(text):
        nonlocal first_chunk
        if cancelled():
            raise InterruptedError
        text = playback.filter(text)
        if not text:
            return
        for data in voice.speech_chunks(text):
            if cancelled():
                raise InterruptedError
            if first_chunk and audio:
                print("First audio ready in", round(time.monotonic() - started, 2), "seconds")
            first_chunk = False
            results.put((epoch, data, False))

    if cancelled():
        return
    if audio:
        text = voice.recognize(audio)
        print("Recognized", len(text.split()), "words")
        if cancelled():
            return
        elapsed = time.monotonic() - started
        routes = ["unrecognized"]
        try:
            prompt = (
                voice.answer(text, history, schedule, deliver, cancelled, route=routes.append)
                if text
                else "Could you repeat that?"
            )
        finally:
            if log_questions:
                try:
                    diagnostics.record(text, routes[-1], elapsed)
                except OSError:
                    print("Unable to write question log")
    deliver(prompt)
    results.put((epoch, b"", True))


def worker():
    import voice

    print("Speech ready")
    while True:
        try:
            job = jobs.get(timeout=300)
        except queue.Empty:
            try:
                diagnostics.expire()
            except OSError:
                print("Unable to prune question log")
            continue
        try:
            process_turn(voice, media, *job, log_questions=__name__ == "__main__")
        except InterruptedError:
            continue
        except Exception:
            traceback.print_exc()
            results.put((job[0], voice.speak("Sorry, please try again."), True))


class Media:
    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((HOST, 18000))
        self.epoch = 0
        self.stop()

    def stop(self):
        self.epoch += 1
        self.peer = None
        self.output = b""
        self.buffer = bytearray()
        self.history = CallHistory()
        self.vad = webrtcvad.Vad(2)
        self.recent = deque(maxlen=10)
        self.preroll = bytearray()
        self.silent = self.voiced = 0
        self.busy = False

    def start(self, port, message):
        self.stop()
        self.peer = (PHONE, port)
        self.seq, self.stamp, self.ssrc = (
            random.randrange(65536),
            random.getrandbits(32),
            random.getrandbits(32),
        )
        self.due = time.monotonic() + 0.24
        self.last = time.monotonic()
        self.first = True
        self.busy = True
        jobs.put((self.epoch, message, None, self.history))
        print("Audio connected", port)

    def tick(self):
        while not results.empty():
            epoch, data, final = results.get()
            if epoch == self.epoch:
                self.output += data
                self.busy = not final
                if data:
                    print("Speaking", len(data) // 8, "ms")
        now = time.monotonic()
        if not self.peer or now < self.due:
            return
        header = struct.pack("!BBHII", 128, 0, self.seq, self.stamp, self.ssrc)
        self.sock.sendto(header + self.output[:160].ljust(160, b"\xff"), self.peer)
        self.output = self.output[160:]
        self.seq = (self.seq + 1) % 65536
        self.stamp = (self.stamp + 160) % 4294967296
        self.due = max(now, self.due + 0.02)

    def receive(self):
        packet, addr = self.sock.recvfrom(4096)
        if not self.peer or addr[0] != PHONE or len(packet) < 13 or packet[1] & 127:
            return
        if self.first:
            print("Handset audio received", addr)
            self.first = False
        self.last = time.monotonic()
        offset = 12 + 4 * (packet[0] & 15)
        if packet[0] & 16:
            offset += 4 + 4 * int.from_bytes(packet[offset + 2 : offset + 4], "big")
        data = packet[offset:]
        if not data:
            return
        pcm = audioop.ulaw2lin(data, 2)
        volume = audioop.rms(pcm, 2)
        if self.busy or self.output:
            # Retain the onset while rejecting brief clicks and low-level handset echo.
            self.preroll.extend(data)
            self.preroll = self.preroll[-3200:]
            voiced = len(data) in (80, 160, 240) and self.vad.is_speech(pcm, 8000)
            self.recent.append(len(data) if voiced and volume > 430 else 0)
            if sum(self.recent) < 960:
                return
            self.epoch += 1
            self.busy = False
            self.output = b""
            self.buffer = self.preroll[: -len(data)]
            self.voiced = sum(self.recent) - self.recent[-1]
            self.silent = 0
            print("Caller interrupted reply")
        self.preroll.clear()
        self.recent.clear()
        self.buffer.extend(data)
        if volume > 185:
            self.voiced += len(data)
            self.silent = 0
        else:
            self.silent += len(data)
        if not self.voiced:
            self.buffer = self.buffer[-2400:]
        elif self.silent > 3520 or len(self.buffer) > 120000:
            if self.voiced >= 960:
                self.busy = True
                jobs.put((self.epoch, None, bytes(self.buffer), self.history))
            self.voiced = self.silent = 0
            self.buffer.clear()


def dispatch(line):
    if not line.cid and not quiet.exists():
        message = schedule.due()
        if message:
            line.ring(message)


def run():
    import ctypes

    ctypes.windll.winmm.timeBeginPeriod(1)
    threading.Thread(target=worker, daemon=True).start()
    print("Deskline listening on", HOST)
    while True:
        try:
            ready, _, _ = select.select(
                [line.sock, media.sock], [], [], 0.006 if line.active else 0.2
            )
            if quiet.exists():
                if line.cid:
                    line.send(line.request("BYE" if line.active else "CANCEL"))
                media.stop()
                return
            if line.sock in ready:
                line.receive()
            if media.sock in ready:
                media.receive()
            media.tick()
            line.tick()
            if line.active and time.monotonic() - media.last > 90:
                line.send(line.request("BYE"))
                line.end()
            if trigger.exists() and not quiet.exists():
                fresh = 0 <= time.time() - trigger.stat().st_mtime <= 10
                trigger.unlink(missing_ok=True)
                if fresh and not line.cid:
                    schedule(0, "Hi, this is Deskline. How can I help?")
            dispatch(line)
        except Exception:
            traceback.print_exc()
            time.sleep(0.1)


if __name__ == "__main__":
    if quiet.exists():
        raise SystemExit("Quiet mode is enabled.")
    media = Media()
    line = Line(media.start, media.stop)
    run()
