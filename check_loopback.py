"""Silent end-to-end test. Run as its own process. No handset, microphone or speakers."""

import argparse
import socket
import struct
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

LOOP = "127.0.0.1"


def only_loopback(event, args):
    if event in ("subprocess.Popen", "os.system", "os.startfile"):
        raise PermissionError("Diagnostic cannot launch applications")
    if event in ("socket.bind", "socket.connect", "socket.sendto"):
        if args[1][0] != LOOP:
            raise PermissionError("Loopback diagnostic refuses external addresses")


def check(condition, details):
    if not condition:
        raise RuntimeError(details)


def exercise(folder, files=False, interrupt=False):
    import deskline
    import sip
    import voice

    # These module settings are process-local. Neither the real quiet flag nor
    # any phone configuration is modified by the test.
    sip.HOST = sip.PHONE = deskline.HOST = deskline.PHONE = LOOP
    deskline.quiet = folder / "stop"
    deskline.trigger = folder / "unused"
    deskline.media = deskline.Media()
    deskline.line = sip.Line(deskline.media.start, deskline.media.stop)
    voice.settings = voice.SynthesisConfig(length_scale=1, noise_scale=0, noise_w_scale=0)
    command = voice.speak("Remind me in ten seconds to check the oven.")
    hello = voice.speak("Hello, I am here.")
    hangup = voice.speak("Please hang up.")
    aside = voice.speak("They left their shoes by the door.")
    if interrupt:
        import audioop

        question = voice.speak("What is five plus five?")
        question = audioop.lin2ulaw(audioop.mul(audioop.ulaw2lin(question, 2), 2, 0.22), 2)
        long_request = voice.speak("What can you do?")
    if files:
        import file_tools
        from spoken import is_code

        files_dir = folder / "Documents"
        files_dir.mkdir()
        for i, name in enumerate(("orange", "purple", "yellow", "silver", "green", "blue"), 1):
            (files_dir / (name + ".txt")).write_bytes(bytes(i * 1024))
        file_tools.roots = lambda scope: [files_dir]
        file_request = voice.speak("Show me the five largest files.")
        followup = voice.speak("Where is the second one?")
        repeat = voice.speak("How much space do they take up?")

    signal = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    audio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for sock in (signal, audio):
        sock.bind((LOOP, 0))
        sock.settimeout(3)
    sim_port = signal.getsockname()[1]
    rtp_port = audio.getsockname()[1]
    offer = sip.sdp().replace("audio 18000", f"audio {rtp_port}")
    target = (LOOP, 5060)
    line = threading.Thread(target=deskline.run, daemon=True)
    line.start()

    def send(first, fields, body=""):
        signal.sendto(sip.wire(first, fields, body), target)

    def receive(expected, timeout=3):
        signal.settimeout(timeout)
        packet, addr = signal.recvfrom(16384)
        parts, fields, body = sip.parse(packet)
        check(addr == target and " ".join(parts).startswith(expected), parts)
        return fields, body

    def request(method, seq, cid, remote, local, body=""):
        fields = {
            "Via": f"SIP/2.0/UDP {LOOP}:{sim_port};branch=z9hG4bK{sip.token()}",
            "From": local,
            "To": remote,
            "Call-ID": cid,
            "CSeq": f"{seq} {method}",
            "Contact": f"<sip:100@{LOOP}:{sim_port}>",
        }
        send(f"{method} sip:101@{LOOP}:5060 SIP/2.0", fields, body)

    sequence = 0

    def talk(clip):
        nonlocal sequence
        start = time.monotonic()
        for n, offset in enumerate(range(0, len(clip) + 4800, 160)):
            frame = clip[offset : offset + 160].ljust(160, b"\xff")
            audio.sendto(
                struct.pack("!BBHII", 128, 0, sequence % 65536, sequence * 160, 11) + frame,
                (LOOP, 18000),
            )
            sequence += 1
            time.sleep(max(0, start + (n + 1) * 0.02 - time.monotonic()))
        return start

    def listen():
        stream = bytearray()
        first = None
        last = None
        started = time.monotonic()
        quiet_frames = 0
        while time.monotonic() - started < 40:
            packet, addr = audio.recvfrom(512)
            check(addr == (LOOP, 18000) and len(packet) == 172, "Unexpected RTP frame")
            version, payload, seq, stamp, source = struct.unpack("!BBHII", packet[:12])
            check((version, payload) == (128, 0), "Expected PCMU")
            if last:
                check((seq, stamp, source) == last, "RTP discontinuity")
            last = ((seq + 1) % 65536, (stamp + 160) % 4294967296, source)
            chunk = packet[12:]
            if chunk != b"\xff" * 160:
                if first is None:
                    first = time.monotonic()
                quiet_frames = 0
            else:
                quiet_frames += 1
            if first is not None:
                stream.extend(chunk)
                if quiet_frames >= 20:
                    return bytes(stream), first - started
        raise TimeoutError("No complete speech received")

    try:
        local = f"<sip:100@{LOOP}>;tag=sim"
        remote = f"<sip:101@{LOOP}>"
        request("REGISTER", 1, "registration", remote, local)
        registered, _ = receive("SIP/2.0 200")
        check(registered.get("expires") == "300", "Missing registration lease")
        request("INVITE", 1, "inbound", remote, local, offer)
        answered, body = receive("SIP/2.0 200")
        check(sip.audio_port(body) == 18000, "Wrong media negotiation")
        request("ACK", 1, "inbound", answered["to"], local)
        greeting, _ = listen()
        check(len(greeting) > 4000, "Missing greeting")
        # Pace frames like a real phone. The digital silence marks end of speech.
        if interrupt:
            talk(long_request)
            for _ in range(250):
                if audio.recvfrom(512)[0][12:] != bytes([255]) * 160:
                    break
            else:
                raise TimeoutError("No reply to interrupt")
            # Speak over a live reply. Drain the previous audio during capture.
            epoch = deskline.media.epoch
            start = time.monotonic()
            cut = None
            for i in range(0, len(question) + 4800, 160):
                frame = question[i : i + 160].ljust(160, bytes([255]))
                audio.sendto(
                    struct.pack("!BBHII", 128, 0, sequence, sequence * 160, 11) + frame,
                    (LOOP, 18000),
                )
                sequence += 1
                audio.recvfrom(512)
                if cut is None and deskline.media.epoch != epoch:
                    cut = time.monotonic() - start
                    check(not deskline.media.output, "Old reply still queued")
            check(cut is not None and cut < 0.65, f"Late interruption {cut}")
            reply, _ = listen()
            heard = voice.recognize(bytes([255]) * 1600 + reply, caller=False)
            print("Interrupted after", round(cut, 3), "seconds, replacement:", heard)
            check("10" in heard or "ten" in heard, "Missing replacement answer")
        if files:
            for question, expected in (
                (file_request, "blue"),
                (followup, "green"),
                (repeat, "kilobytes"),
            ):
                talk(question)
                reply, _ = listen()
                # The caller vocabulary hint biases transcription of long lists.
                heard = voice.recognize(reply, caller=False)
                print("Spoken file answer:", heard)
                check(expected in heard and not is_code(heard), "Incorrect spoken file lookup")
        start = talk(command)
        confirmation, latency = listen()
        request("BYE", 2, "inbound", answered["to"], local)
        receive("SIP/2.0 200")
        spoken = voice.recognize(confirmation)
        print("Spoken confirmation:", spoken)
        check("call" in spoken and "oven" in spoken, "Wrong reminder confirmation")
        invite, body = receive("INVITE", 12)
        delay = time.monotonic() - start - len(command) / 8000
        check(9.8 <= delay <= 15, f"Unexpected callback delay {delay}")
        check(sip.audio_port(body) == 18000, "Missing outbound SDP")
        reply = {k: invite[k] for k in ("via", "from", "to", "call-id", "cseq")}
        reply["to"] += ";tag=callback"
        send("SIP/2.0 180 Ringing", reply.copy())
        send("SIP/2.0 200 OK", reply, offer)
        receive("ACK")
        # Drain residual inbound-call frames before checking the new RTP sequence.
        audio.setblocking(False)
        try:
            while True:
                audio.recvfrom(512)
        except BlockingIOError:
            pass
        audio.settimeout(3)
        greeting, _ = listen()
        first = voice.recognize(greeting, caller=False)
        print("Presence check:", first)
        check("oven" not in first and "hello" in first, "Callback disclosed message before pickup")
        talk(aside)
        time.sleep(0.65)
        check(
            deskline.media.history.focus.waiting is not None,
            "Background speech released the reminder",
        )
        talk(hello)
        callback, _ = listen()
        talk(hangup)
        ending, _ = receive("BYE", 8)
        check(ending["call-id"] == invite["call-id"], "Hangup on wrong call")
        send("SIP/2.0 200 OK", {k: ending[k] for k in ("via", "from", "to", "call-id", "cseq")})
        print("Voice hangup verified")
        heard = voice.recognize(callback)
        print("Spoken callback:", heard)
        check("oven" in heard, "Missing reminder audio")
        check(deskline.line.cid is None and not deskline.schedule.items, "Call did not clear")
        print(f"PASS. First reply {latency + 0.6:.2f}s after speech, callback at {delay:.2f}s.")
    finally:
        deskline.quiet.touch()
        line.join(2)
        for sock in (signal, audio, deskline.media.sock, deskline.line.sock):
            sock.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--files",
        action="store_true",
        help="Test file lookup and two follow-up questions before the callback",
    )
    parser.add_argument(
        "--interrupt", action="store_true", help="Speak quietly over an active answer"
    )
    options = parser.parse_args()
    sys.addaudithook(only_loopback)
    with TemporaryDirectory() as tmp:
        exercise(Path(tmp), options.files, options.interrupt)
