"""Tests use private temporary storage and never schedule a physical call."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
import time

import file_tools
import personal
import projects
import voice
from reminders import Reminders


class PersonalTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.enterContext(patch.object(personal, "DB", self.folder / "prefs.db"))
        self.history = file_tools.CallHistory()
        self.schedule = Reminders()

    def ask(self, text):
        return voice.answer(text, self.history, self.schedule)

    def test_memory(self):
        self.ask("remember that i have school at eight")
        self.history = file_tools.CallHistory()
        self.assertIn("school", self.ask("what do you remember about me"))
        self.assertIn("school", personal.context())
        self.ask("remember that my password is test")
        self.assertNotIn("password", personal.context())
        self.ask("be more concise")
        self.assertIn("one short sentence", personal.context())
        self.ask("forget that")
        self.assertNotIn("school", personal.context())

    def test_real_followup(self):
        with (
            patch("computer.top_programs", return_value="Result.") as top,
            patch("voice.generate") as chat,
        ):
            self.ask("the cpu usage")
            self.assertEqual(self.ask(" ".join(["what's taking so much of it"] * 5)), "Result.")
            top.assert_called_once_with(True, None)
            self.ask("ram usage")
            self.ask("no i'm saying like what's taking so much usage")
            top.assert_called_with(False, None)
            chat.assert_not_called()

    def test_morning(self):
        with patch("projects.Path.exists", return_value=False):
            self.assertIn(
                "tomorrow", self.ask("call me tomorrow morning with the weather and news")
            )
        self.assertEqual(self.schedule.items[0][1], projects.BRIEF)
        self.assertGreater(self.schedule.items[0][0], time.monotonic())
        self.ask("cancel all reminders")
        self.assertFalse(self.schedule.items)

    def test_background(self):
        with (
            patch("projects.Path.exists", return_value=False),
            patch("agent.research", return_value="Some research.") as lookup,
        ):
            self.assertIn("call", self.ask("research small laptops and call me back"))
            self.history = file_tools.CallHistory()
            for i in range(100):
                if not projects.pending:
                    break
                time.sleep(0.01)
            self.assertEqual(self.schedule.due(), "Some research.")
            self.assertEqual(lookup.call_args.args[0], "small laptops")

    def test_cancel(self):
        event = threading.Event()
        projects.start(self.schedule, lambda stopped: event.wait(1) and "Never play.")
        self.ask("cancel background task")
        event.set()
        for i in range(100):
            if not projects.pending:
                break
            time.sleep(0.01)
        self.assertFalse(self.schedule.items)

    def test_website(self):
        with (
            patch("projects.OUTPUT", self.folder),
            patch(
                "agent.complete",
                return_value=dict(title="<script>", tagline="Hello", about="Welcome"),
            ),
        ):
            self.assertIn("saved", self.ask("build a website for a coffee shop"))
            html = next(self.folder.glob("*.html")).read_text(encoding="utf8")
            self.assertIn("&lt;script&gt;", html)
            self.assertNotIn("<script>", html)

    def test_pdf(self):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject

        writer = PdfWriter()
        page = writer.add_blank_page(width=300, height=300)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
        )
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 10 10 Td (The project is green.) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
        writer.write(self.folder / "report.pdf")
        with (
            patch("file_tools.roots", return_value=[self.folder]),
            patch("agent.complete", return_value="Green.") as model,
        ):
            self.assertIn("Green.", self.ask("summarize the latest pdf in downloads"))
            self.assertIn("green", model.call_args.args[1])

    @unittest.skipUnless(os.getenv("DESKLINE_MODEL_TESTS"), "local models")
    def test_natural_voice(self):
        self.ask("use the natural voice")
        audio = voice.speak("You have three apps open.")
        self.assertEqual(personal.setting("voice", ""), "natural")
        self.assertIn("apps", voice.recognize(audio, caller=False))
        self.ask("switch to the fast voice")
        self.assertEqual(personal.setting("voice", ""), "fast")
