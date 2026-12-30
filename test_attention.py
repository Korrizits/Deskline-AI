"""Local presence, voice selection and alarm checks, no live phone."""

from datetime import datetime
from zoneinfo import ZoneInfo
import queue
import audioop
import unittest
from unittest.mock import Mock, patch
import os
import numpy as np
import attention
import deskline
import file_tools
import voice
from reminders import Alarm, Reminders


class AttentionTests(unittest.TestCase):
    def test_default(self):
        with (
            patch("personal.values", return_value=[]),
            patch("natural.chunks", return_value=[b"voice"]),
        ):
            self.assertEqual(voice.speak("hello"), b"voice")

    def test_pickup(self):
        f = attention.Attention("private reminder")
        for word in (
            "",
            "the",
            "oh",
            "okay",
            "what time is it",
            "they went to the store",
            "hello everyone welcome back",
        ):
            self.assertFalse(f.accept(word, b""))
        for word in (
            "hello i am here hello i am here hello i am here",
            "hi",
            "yes",
            "hello",
            "i'm here",
            "hello i am here",
            "yes go ahead",
        ):
            self.assertTrue(f.accept(word, b""))
        f.last_reply = 10
        self.assertIsNone(f.idle(17))
        self.assertEqual(f.idle(18), attention.RETRY)
        self.assertIsNone(f.idle(28))

    def test_stationary_noise(self):
        with patch("deskline.socket.socket"), patch("deskline.jobs", queue.Queue()) as jobs:
            rng = np.random.default_rng(12)
            for level in (70, 160, 240, 400, 900):
                media = deskline.Media()
                for _ in range(300):
                    noise = rng.normal(0, level, 80).astype(np.int16)
                    media.listen(audioop.lin2ulaw(noise.tobytes(), 2))
                for _ in range(60):
                    media.listen(bytes([255]) * 80)
                self.assertTrue(jobs.empty(), level)
                media.output = b"speaking"
                before = media.epoch
                for _ in range(60):
                    noise = rng.normal(0, level, 80).astype(np.int16)
                    media.listen(audioop.lin2ulaw(noise.tobytes(), 2))
                self.assertEqual(before, media.epoch)

    def test_check_in_once(self):
        f = attention.Attention()
        f.last_reply = 0
        f.check_in = True
        self.assertIsNone(f.idle(5))
        self.assertTrue(f.idle(15))
        self.assertIsNone(f.idle(40))

    def test_timeout(self):
        with (
            patch("deskline.socket.socket"),
            patch("deskline.jobs"),
            patch("deskline.results", queue.Queue()),
        ):
            media = deskline.Media()
            media.start(1234, "private alarm", callback=True)
            media.due = 0
            media.history.focus.deadline = 0
            media.tick()
            self.assertTrue(media.end_requested)
            self.assertFalse(media.output)

    def test_turn_filter(self):
        history = file_tools.CallHistory()
        history.focus = attention.Attention("check the oven")
        engine = Mock()
        engine.recognize.side_effect = ["tell me the weather", "hello", "what time is it"]
        engine.speech_chunks.side_effect = lambda text: [text.encode()]
        engine.answer.return_value = "Noon."
        with patch("deskline.results", queue.Queue()):
            for i in range(3):
                deskline.process_turn(engine, Mock(epoch=1), 1, None, b"audio", history)
                if not i:
                    engine.speech_chunks.assert_not_called()
        self.assertEqual(
            [c.args[0] for c in engine.speech_chunks.call_args_list], ["check the oven", "Noon."]
        )
        engine.answer.assert_called_once()

    def test_second_voice_and_override(self):
        f = attention.Attention()
        data = bytes(17000)
        with patch(
            "attention.embedding",
            side_effect=[np.array([1, 0]), np.array([0, 1]), np.array([0, 1])],
        ):
            self.assertTrue(f.accept("what is the weather", data))
            self.assertFalse(f.accept("what is the time", data))
            self.assertTrue(f.accept("hey deskline what time is it", data))
        f.control("turn on focus mode")
        self.assertFalse(f.accept("open calculator", b""))
        self.assertTrue(f.accept("desk line open calculator", b""))
        self.assertTrue(f.accept("stop", b""))

    @unittest.skipUnless(os.getenv("DESKLINE_MODEL_TESTS"), "local models")
    def test_two_synthetic_voices(self):
        f = attention.Attention()

        def clip(text):
            return voice.speak(text) + bytes([255]) * 3600

        with patch("personal.setting", return_value="natural"):
            self.assertTrue(
                f.accept(
                    "what is the weather like", clip("Can you tell me what the weather is like?")
                )
            )
            self.assertIsNotNone(f.profile)
            self.assertTrue(f.accept("where is the second one", clip("Where is the second one?")))
        with patch("personal.setting", return_value="fast"):
            self.assertFalse(
                f.accept("show me the five largest files", clip("Show me the five largest files."))
            )

    def test_alarm_and_snooze(self):
        schedule = Reminders()
        history = file_tools.CallHistory()
        now = datetime(2026, 12, 30, 20, 0, tzinfo=ZoneInfo("America/Indiana/Indianapolis"))
        with (
            patch("actions.local_now", return_value=now),
            patch("reminders.time.monotonic", return_value=0),
        ):
            for text in (
                "set an alarm for 7 30 a m",
                "wake me up tomorrow at seven thirty am",
                "set alarm for 730 am",
            ):
                self.assertIn("tomorrow at 7:30 AM", voice.answer(text, history, schedule))
                due, message = schedule.items.pop()
                self.assertEqual(due, 11.5 * 3600)
                self.assertIsInstance(message, Alarm)
            voice.answer("set an alarm for seven", history, schedule)
            self.assertFalse(schedule.items)
            history.callback = message
            self.assertIn("Snoozed", voice.answer("snooze for five minutes", history, schedule))
            self.assertEqual(schedule.items[0][0], 300)
            schedule(15, "ordinary reminder")
            self.assertIn("canceled", voice.answer("cancel all alarms", history, schedule))
            self.assertEqual(schedule.items, [(15, "ordinary reminder")])
            history.callback = Alarm("Time to check the oven.")
            voice.answer("snooze", history, schedule)
            self.assertIn("check the oven", schedule.items[-1][1])
