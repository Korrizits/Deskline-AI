"""Offline checks. Run with the installed environment while llama.cpp is running."""

import os
import threading
import audioop
import unittest
from unittest.mock import Mock, patch
import socket
import deskline
import actions
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import provision
import sip
import voice


class PhoneTests(unittest.TestCase):
    def test_lease(self):
        packet = b"\x01\x01\x06" + bytes(233) + bytes.fromhex("63825363350101ff")
        offer = provision.reply(packet)
        self.assertEqual(offer[16:20], socket.inet_aton(provision.PHONE))
        self.assertIn(b"http://192.168.247.1:8088", offer)
        self.assertIsNone(provision.reply(b"bad"))

    def test_codec(self):
        self.assertEqual(sip.audio_port(sip.sdp()), 18000)
        self.assertIsNone(sip.audio_port("m=audio 2222 RTP/AVP 8\r\n"))

    def test_busy_retry_uses_original_transaction(self):
        with patch("sip.socket.socket") as sock, patch("builtins.print"):
            start, stop = Mock(), Mock()
            line = sip.Line(start, stop)
            line.ring("First")
            transport = sock.return_value
            invite = sip.parse(transport.sendto.call_args.args[0])[1]
            response = sip.wire(
                "SIP/2.0 486 Busy Here",
                {"Call-ID": line.cid, "CSeq": "1 INVITE", "To": "<sip:100@phone>;tag=busy"},
            )
            transport.recvfrom.return_value = (response, line.peer)
            line.receive()
            ack = transport.sendto.call_args.args[0]
            self.assertEqual(sip.parse(ack)[1]["via"], invite["via"])
            self.assertIsNone(line.cid)
            line.ring("Second")
            second = line.cid
            line.receive()
            self.assertEqual(transport.sendto.call_args.args[0], ack)
            self.assertEqual(line.cid, second)
            start.assert_not_called()
            stop.assert_called_once()

    def test_malformed_requests_do_not_disrupt_a_call(self):
        with patch("sip.socket.socket") as sock, patch("builtins.print"):
            line = sip.Line(Mock(), Mock())
            line.ring("Test")
            current = line.cid
            for raw in (b"", b"REGISTER sip:x SIP/2.0", b"SIP/2.0 invalid"):
                sock.return_value.recvfrom.return_value = (raw, line.peer)
                line.receive()
            self.assertEqual(line.cid, current)
            self.assertFalse(line.active)

    def test_outgoing_dialog(self):
        with patch("sip.socket.socket") as sock, patch("builtins.print"):
            start, stop = Mock(), Mock()
            line = sip.Line(start, stop)
            line.ring("Reminder")
            transport = sock.return_value
            self.assertTrue(transport.sendto.call_args.args[0].startswith(b"INVITE "))
            headers = {"Call-ID": line.cid, "CSeq": "1 INVITE", "To": "<sip:100@phone>;tag=abc"}
            transport.recvfrom.return_value = (
                sip.wire("SIP/2.0 200 OK", headers, sip.sdp()),
                line.peer,
            )
            line.receive()
            line.receive()
            start.assert_called_once_with(18000, "Reminder", callback=True)
            self.assertTrue(transport.sendto.call_args.args[0].startswith(b"ACK "))


class VoiceTests(unittest.TestCase):
    def setUp(self):
        # Keep the test utterance identical across runs. Production keeps voice variation.
        settings = voice.SynthesisConfig(length_scale=1, noise_scale=0, noise_w_scale=0)
        self.enterContext(patch.object(voice, "settings", settings))

    def test_commands(self):
        with patch("actions.subprocess.Popen") as launch:
            for app in ("calculator", "notepad"):
                text = voice.recognize(voice.speak("open " + app))
                self.assertEqual(text, "open " + app)
                self.assertEqual(voice.answer(text, [], Mock()), "Opening " + app)
            self.assertEqual(launch.call_count, 2)
            with patch("voice.generate", return_value="No"):
                voice.answer("open calculator and run a command", [], Mock())
            self.assertEqual(launch.call_count, 2)

    def test_callbacks(self):
        schedule = Mock()
        for phrase in (
            "call me in ten seconds",
            "call me back in ten seconds",
            "call me in ten seconds to check the oven",
        ):
            text = voice.recognize(voice.speak(phrase))
            with patch(
                "voice.generate", side_effect=AssertionError("Unexpected model fallback: " + text)
            ):
                result = voice.answer(text, [], schedule)
            self.assertIn("I will call you", result)
            self.assertEqual(schedule.call_args.args[0], 10)
        self.assertEqual(schedule.call_args.args[1], "check the oven")
        voice.answer("call me in 25 hours", [], schedule)
        self.assertEqual(schedule.call_count, 3)

    @patch("deskline.quiet", Mock(exists=lambda: False))
    @patch("deskline.schedule", deskline.Reminders())
    def test_handset_callback_pipeline(self):
        with patch("deskline.socket.socket"):
            media = deskline.Media()
        media.peer = (provision.PHONE, 2222)
        media.first = True
        audio = voice.speak("call me in ten seconds to check the oven") + b"\xff" * 4800
        for i in range(0, len(audio), 160):
            packet = b"\x80" + bytes(11) + audio[i : i + 160]
            media.sock.recvfrom.return_value = packet, media.peer
            media.receive()
        _, _, utterance, history = deskline.jobs.get_nowait()
        heard = voice.recognize(utterance)
        line = Mock(cid="busy")
        with patch("deskline.time.monotonic", return_value=10) as clock:
            voice.answer(heard, history, deskline.schedule)
            line.cid = None
            clock.return_value = 19
            deskline.dispatch(line)
            line.ring.assert_not_called()
            clock.return_value = 20
            line.cid = "busy"
            deskline.dispatch(line)
            line.ring.assert_not_called()
            line.cid = None
            deskline.dispatch(line)
            deskline.dispatch(line)
            line.ring.assert_called_once_with("check the oven")

    def test_interruption(self):
        with patch("deskline.socket.socket"):
            media = deskline.Media()
        media.peer = (provision.PHONE, 2222)
        media.first = False
        media.due = float("inf")
        media.output = voice.speak("This is a long unfinished answer.")
        media.busy = True
        epoch = media.epoch

        def send(audio):
            for i in range(0, len(audio), 160):
                packet = b"\x80" + bytes(11) + audio[i : i + 160].ljust(160, b"\xff")
                media.sock.recvfrom.return_value = packet, media.peer
                media.receive()

        send(b"\xff" * 3200)
        self.assertEqual(epoch, media.epoch)
        send(voice.speak("what time is it") + b"\xff" * 4800)
        self.assertEqual(epoch + 1, media.epoch)
        deskline.results.put((epoch, b"stale speech", True))
        media.tick()
        self.assertFalse(media.output)
        new_epoch, _, audio, _ = deskline.jobs.get_nowait()
        self.assertEqual(media.epoch, new_epoch)
        self.assertEqual(voice.recognize(audio), "what time is it")
        self.assertEqual(voice.answer("stop", [], Mock()), "")

    def test_echo_and_clicks_do_not_interrupt(self):
        with patch("deskline.socket.socket"):
            media = deskline.Media()
        media.busy = True
        epoch = media.epoch
        data = voice.speak("The answer is ten.")
        for start in range(0, len(data) - 160, 160):
            frame = data[start : start + 160]
            pcm = audioop.ulaw2lin(frame, 2)
            media.reference.extend(pcm)
            del media.reference[:-6400]
            echo = audioop.lin2ulaw(audioop.mul(pcm, 2, 0.6), 2)
            media.listen(echo[:80])
            media.listen(echo[80:])
        media.listen(b"\x80" * 80)
        for _ in range(30):
            media.listen(b"\xff" * 80)
        self.assertEqual(media.epoch, epoch)
        self.assertTrue(media.busy)

    def test_cancel_before_first_token(self):
        stopped = threading.Event()
        release = threading.Event()

        def stall(*args, **kwargs):
            stopped.set()
            release.wait(2)
            return Mock()

        with patch("voice.urllib.request.urlopen", side_effect=stall):
            start = time.monotonic()
            try:
                with self.assertRaises(InterruptedError):
                    voice.generate({}, [], {}, Mock(), stopped.is_set)
                self.assertLess(time.monotonic() - start, 0.5)
            finally:
                release.set()

    def test_spoken_corrections(self):
        for words in ("stop talking please", "hold on", "that's enough"):
            self.assertEqual(voice.answer(words, [], Mock()), "")
        self.assertEqual(
            voice.answer("wait actually what is five plus five", [], Mock()),
            voice.answer("what is five plus five", [], Mock()),
        )

    @patch("online.weather", return_value="Forecast")
    def test_snow_request(self, weather):
        import online

        self.assertEqual(online.lookup("is there gonna be any snows soon"), "Forecast")
        weather.assert_called_once_with("weather snow")

    def test_cancel_stream(self):
        with patch("voice.urllib.request.urlopen") as server:
            server.return_value.__enter__.return_value = [b"data: [DONE]"]
            with self.assertRaises(InterruptedError):
                voice.generate({}, [], {}, Mock(), lambda: True)

    def test_identity(self):
        schedule = Mock()
        self.assertIn("Deskline", voice.answer("who are you", [], schedule))
        self.assertIn("desk phone", voice.answer("can you call me", [], schedule))
        schedule.assert_not_called()
        voice.answer("call me back", [], schedule)
        self.assertEqual(schedule.call_args.args[0], 10)

    def test_tools(self):
        with TemporaryDirectory() as folder, patch.object(actions, "NOTES", Path(folder) / "notes"):
            self.assertEqual(actions.act("read my notes", None), "No notes yet.")
            actions.act("take a note buy milk", None)
            self.assertEqual(actions.act("read my last note", None), "buy milk")
        self.assertEqual(actions.act("what is 12x7", None), "84.")
        self.assertIn("zero", actions.act("what is 1 divided by 0", None))
        schedule = Mock()
        actions.act("remind me to check the oven in 30 minutes", schedule)
        schedule.assert_called_once_with(1800, "check the oven")
        self.assertIn("free", actions.act("how much storage is left", None))
        self.assertIsNone(actions.act("open powershell", None))

    @unittest.skipUnless(os.getenv("DESKLINE_MODEL_TESTS") == "1", "requires an idle model server")
    def test_streamed_followup(self):
        history = []
        for question, target in [
            ("what is the capital of france", "paris"),
            ("which river runs through that city", "seine"),
        ]:
            chunks = []
            start = time.monotonic()

            def speak_chunk(text):
                self.assertTrue(voice.speak(text))
                if not chunks:
                    print("First speech", round(time.monotonic() - start, 2), "seconds")
                chunks.append(text)

            tail = voice.answer(question, history, Mock(), speak_chunk)
            if tail:
                speak_chunk(tail)
            self.assertIn(target, " ".join(chunks).lower())
        self.assertEqual(len(history), 4)

    @unittest.skipUnless(os.getenv("DESKLINE_MODEL_TESTS") == "1", "requires an idle model server")
    def test_conversation(self):
        for phrase in ("what time is it", "what can you do", "what is the capital of france"):
            start = time.monotonic()
            text = voice.recognize(voice.speak(phrase))
            self.assertEqual(text, phrase)
            reply = voice.answer(text, [], Mock())
            self.assertGreater(len(voice.speak(reply)), 800)
            print(phrase, round(time.monotonic() - start, 2), "seconds")
        self.assertIn("paris", reply.lower())


if __name__ == "__main__":
    unittest.main()
