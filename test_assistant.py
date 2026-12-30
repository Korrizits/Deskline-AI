"""Isolated tools and conversation tests. No SIP sockets or sound devices."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import threading
import queue
from unittest.mock import Mock, patch

import diagnostics
import actions
import deskline
import online
from reminders import Reminders
import voice


class AssistantTests(unittest.TestCase):
    def test_diagnostics(self):
        with (
            TemporaryDirectory() as folder,
            patch.object(diagnostics, "ENABLE", Path(folder) / "opt-in"),
            patch.object(diagnostics, "RECENT", Path(folder) / "log"),
        ):
            diagnostics.record("disabled", "test", 0.1)
            self.assertFalse(diagnostics.RECENT.exists())
            diagnostics.ENABLE.touch()
            with patch("diagnostics.time.time", return_value=1000):
                for i in range(33):
                    diagnostics.record(f"question {i}", "conversation", 0.25)
                diagnostics.record("take a note secret bananas", "local command", 0.1)
            rows = diagnostics.recent(1001)
            self.assertEqual(len(rows), 30)
            self.assertEqual(rows[-2]["recognition_ms"], 250)
            self.assertNotIn("bananas", str(rows))
            diagnostics.expire()
            self.assertFalse(diagnostics.RECENT.exists())

    def test_natural_phrases(self):
        with (
            patch("voice.generate", side_effect=AssertionError("Unexpected fallback")),
            patch("online.weather", return_value="Sunny"),
        ):
            self.assertIn(
                "reminders", voice.answer("hey what can you actually do for me", [], Mock())
            )
            self.assertEqual(
                voice.answer("can you tell me what the weather is like", [], Mock()), "Sunny"
            )
            schedule = Mock()
            voice.answer("give me a call in five minutes", [], schedule)
            self.assertEqual(schedule.call_args.args[0], 300)

    def test_phone_requests(self):
        with patch("voice.generate") as chat, patch("actions.psutil.cpu_percent", return_value=19):
            self.assertIn(
                "19 percent", voice.answer("what is the cpu usage on my computer", [], Mock())
            )
            self.assertIn("gigabytes", voice.answer("how much ram is free", [], Mock()))
            self.assertIn("welcome", voice.answer("okay thank you", [], Mock()))
            self.assertIn("Fortnite", voice.answer("what is fort crepe", [], Mock()))
            chat.assert_not_called()
            voice.answer("fort night", [], Mock())
            self.assertEqual(chat.call_args.args[2]["content"], "what is Fortnite")

    def test_long_request(self):
        with patch.object(
            voice, "settings", voice.SynthesisConfig(length_scale=1, noise_scale=0, noise_w_scale=0)
        ):
            clip = voice.speak(
                "Can you please remind me in ten minutes to get up from my desk and go downstairs to the kitchen after finishing the rest of my homework so that I can check the oven?"
            )
            self.assertGreater(len(clip), 48000)
            self.assertIn("oven", voice.recognize(clip))

    def test_interrupt_slow_lookup(self):
        started, finish = threading.Event(), threading.Event()

        def delayed(*args):
            started.set()
            finish.wait(2)

        with patch("voice.lookup", delayed):
            try:
                with self.assertRaises(InterruptedError):
                    voice.online_reply("weather", [], started.is_set)
            finally:
                finish.set()

    def test_spoken_reminder_turn(self):
        scheduler = Reminders()
        output = queue.Queue()
        settings = voice.SynthesisConfig(length_scale=1, noise_scale=0, noise_w_scale=0)
        with (
            patch.object(voice, "settings", settings),
            patch.object(deskline, "results", output),
            patch.object(deskline, "schedule", scheduler),
        ):
            audio = voice.speak("remind me in ten minutes to check the oven")
            deskline.process_turn(voice, Mock(epoch=3), 3, None, audio, [])
            parts = []
            while True:
                epoch, data, final = output.get_nowait()
                self.assertEqual(epoch, 3)
                if final:
                    break
                parts.append(data)
            self.assertGreater(len(b"".join(parts)), 8000)
            self.assertIn("check the oven", scheduler.manage("check my timer"))
            self.assertIn("call", voice.recognize(b"".join(parts)))

    def test_no_delivery_in_quiet_mode(self):
        line = Mock(cid=None)
        reminders = Reminders()
        reminders(0, "test")
        with (
            patch.object(deskline, "quiet", Mock(exists=lambda: True)),
            patch.object(deskline, "schedule", reminders),
        ):
            deskline.dispatch(line)
        line.ring.assert_not_called()

    def test_oven_phrases(self):
        for phrase, seconds in [
            ("call me in 10 seconds to check the oven", 10),
            ("please remind me in 10 minutes to check the oven", 600),
            ("call me back in thirty minutes to check the oven", 1800),
            ("remind me to check the oven in twenty five minutes", 1500),
            ("set a ten minute timer for check the oven", 600),
        ]:
            with self.subTest(phrase):
                schedule = Mock()
                actions.act(phrase, schedule)
                schedule.assert_called_once_with(seconds, "check the oven")

    def test_ambiguous_callback(self):
        schedule = Mock()
        with patch("voice.generate") as generate:
            self.assertIn("Please say", voice.answer("call the in 10 seconds", [], schedule))
            schedule.assert_not_called()
            generate.assert_not_called()

    def test_manage(self):
        schedule = Reminders()
        actions.act("remind me in ten minutes to stretch", schedule)
        actions.act("call me in 10 seconds to check the oven", schedule)
        self.assertIn("check the oven", actions.act("check my timer", schedule))
        self.assertIn("several", actions.act("cancel my timer", schedule))
        self.assertIn("check the oven", actions.act("cancel the next reminder", schedule))
        self.assertIn("stretch", actions.act("list my reminders", schedule))
        self.assertIn("canceled", actions.act("cancel all reminders", schedule))
        self.assertFalse(schedule.items)

    def test_tasks(self):
        with (
            TemporaryDirectory() as folder,
            patch.object(actions, "TASKS", Path(folder) / "tasks.json"),
        ):
            actions.act("add water plants to my to-do list", None)
            actions.act("add a task to wash the car", None)
            self.assertIn("water plants", actions.act("what is on my to do list", None))
            self.assertIn("wash the car", actions.act("mark task two as done", None))
            self.assertNotIn("wash the car", actions.act("list my tasks", None))
            self.assertIn("water plants", actions.act("list my tasks", None))

    @patch("online.fetch")
    def test_private_text_stays_local(self, fetch):
        with TemporaryDirectory() as folder, patch.object(actions, "NOTES", Path(folder) / "notes"):
            voice.answer("take a note weather in private", [], Mock())
            voice.answer("remind me in 10 minutes to look up my address", [], Mock())
            voice.answer("call me back", [], Mock())
        fetch.assert_not_called()

    @patch("online.fetch")
    def test_weather_followup(self, fetch):
        fetch.return_value.json.return_value = {
            "current": dict(temperature_2m=54, weather_code=3),
            "daily": dict(
                weather_code=[3, 0],
                temperature_2m_max=[62, 67],
                temperature_2m_min=[40, 46],
                precipitation_probability_max=[10, 5],
            ),
        }
        with patch("online.locate", return_value=dict(name="Seattle", latitude=47, longitude=-122)):
            history = []
            self.assertIn(
                "54 degrees", voice.answer("what is the weather in seattle", history, Mock())
            )
            self.assertIn("High of 67", voice.answer("how about tomorrow", history, Mock()))
        online.report.cache_clear()

    @patch("online.fetch", side_effect=online.requests.Timeout)
    def test_no_fabricated_weather(self, fetch):
        with patch("voice.generate") as generate:
            self.assertIn("could not reach", voice.answer("weather in boston", [], Mock()))
            generate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
