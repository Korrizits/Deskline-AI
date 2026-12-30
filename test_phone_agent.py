"""Real call regressions using generated local files, not the user's data."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import computer
import deskline
import file_tools
from spoken import is_code
import voice


class FileTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        docs = self.folder / "Documents"
        docs.mkdir()
        for n in range(1, 8):
            (docs / f"sample {n}.txt").write_bytes(b" " * n * 1024)
        downloads = self.folder / "Downloads"
        downloads.mkdir()
        (downloads / "test.wav").write_bytes(b"x" * 4100)
        self.enterContext(
            patch(
                "file_tools.roots",
                lambda scope: [self.folder / scope.title()] if scope else [self.folder],
            )
        )
        for func in ("voice.generate", "agent.terminal", "agent.research"):
            self.enterContext(patch(func, side_effect=AssertionError("Unexpected " + func)))
        self.history = file_tools.CallHistory()
        self.parts = []
        self.routes = []

    def ask(self, text):
        return voice.answer(text, self.history, Mock(), self.parts.append, route=self.routes.append)

    def test_actual_incident(self):
        result = self.ask("show me the five largest files")
        self.assertEqual(self.parts, ["Getting that."])
        self.assertEqual(self.routes, ["files"])
        self.assertIn("sample 7", result)
        self.assertIn("5.", result)
        self.assertEqual(len(self.history.selection.files), 5)
        self.assertEqual(self.ask("so"), "")
        self.assertIn("sample 6", self.ask("where is the second one"))
        self.assertIn("26 kilobytes", self.ask("how much space do they take up"))
        other = self.ask("what about downloads")
        self.assertIn("test.wav", other)
        self.assertEqual(self.ask("repeat that"), other)
        self.assertFalse(self.history, "Private metadata must stay outside chat context")

    def test_no_cross_call_context(self):
        self.ask("show me the 5 biggest files")
        self.assertIsNone(file_tools.respond("where is the second one", file_tools.CallHistory()))
        self.ask("check my windows version")
        self.assertIsNone(file_tools.respond("where is the second one", self.history))

    def test_cancel_and_scope(self):
        self.assertIn("sample 7", self.ask("agent show me the two largest files in documents"))
        self.assertNotIn("test.wav", self.history.last_answer)
        with self.assertRaises(InterruptedError):
            file_tools.scan([self.folder], "largest", 1, lambda: True)
        files, partial = file_tools.scan([self.folder], "largest", 3, None, limit=1)
        self.assertTrue(partial)
        self.assertEqual(files, [])

    def test_no_command_in_name(self):
        (self.folder / "Get-Process.ps1").write_bytes(b"x" * 9000)
        text = self.ask("show me the largest file")
        self.assertNotIn("Get-Process", text)
        self.assertNotIn("ps1", text)

    def test_local_search_stays_private(self):
        self.assertIn("test.wav", self.ask("search my downloads for the largest files"))
        self.assertEqual(self.routes[-1], "files")

    def test_read_only(self):
        for text in (
            "delete my largest files",
            "remind me to back up my biggest files",
            "take a note about my biggest files",
        ):
            self.assertIsNone(file_tools.respond(text, self.history))


class ConversationTests(unittest.TestCase):
    def test_fillers_dont_continue_a_reply(self):
        with patch("voice.generate") as model:
            for text in ["so", "um", "okay", "well", "uh", "yeah"]:
                self.assertEqual(voice.answer(text, [], Mock()), "")
            model.assert_not_called()

    def test_generated_scripts_are_blocked(self):
        scripts = [
            "PowerShell Get-ChildItem -Path C:\\ -File | Sort-Object Length",
            "Run the following command: dir /s",
            "Here is the command: Get-Process",
            "PS C:\\Users\\Example> whoami",
            "Get-ChildItem",
            chr(96) * 3 + "powershell\nGet-Date\n" + chr(96) * 3,
            "cmd.exe /c dir",
            "You could type this command in your terminal.",
            "powershell -NoProfile",
            "Here is a script: $a = 1",
            'python -c "print(1)"',
            "Get\u200b-Process",
        ]
        for text in scripts:
            with self.subTest(text=text):
                self.assertTrue(is_code(text), text)
                out = []
                with patch("voice.generate", return_value=text):
                    result = voice.answer("explain something", [], Mock(), out.append)
                    self.assertNotIn(text, result)
                    self.assertEqual(out, [])
        for normal in [
            "Your CPU is at 12 percent.",
            "Rain is likely in the afternoon.",
            "A command is an instruction.",
            "The best-known example is water.",
        ]:
            self.assertFalse(is_code(normal), normal)

    def test_bad_stream_never_reaches_speaker(self):
        chunks = [
            "Use the following command:",
            "Get-ChildItem",
            " -Path C:\\",
            " | Sort-Object Length",
        ]
        response = [
            b"data: " + json.dumps({"choices": [{"delta": {"content": chunk}}]}).encode()
            for chunk in chunks
        ]
        out = []
        history = []
        with patch("voice.urllib.request.urlopen") as server:
            server.return_value.__enter__.return_value = response
            tail = voice.answer("please explain it", history, Mock(), out.append)
        self.assertNotIn("Get-ChildItem", " ".join(out + [tail]))
        self.assertNotIn("command", " ".join(out + [tail]))
        self.assertFalse(history)

    def test_second_guard_catches_bypassed_voice(self):
        fake = Mock()
        fake.recognize.return_value = "testing"

        def emit_code(text, history, schedule, emit, cancelled, route):
            emit("Get-ChildItem -Path C:\\ | Sort-Object")
            emit("more script fragments")
            return "dir /s"

        fake.answer.side_effect = emit_code
        fake.speech_chunks.return_value = [b"test"]
        with patch("deskline.results"):
            deskline.process_turn(fake, Mock(epoch=2), 2, None, b"audio", [])
        fake.speech_chunks.assert_called_once()
        self.assertFalse(is_code(fake.speech_chunks.call_args.args[0]))

    def test_builtin_first_and_repeat(self):
        h = file_tools.CallHistory()
        with patch("voice.generate") as chat, patch("agent.terminal") as terminal:
            for text in (
                "can you check ram usage can you check ram usage",
                "can you check rem usage",
                "can you check our am usage",
            ):
                self.assertIn("Memory is", voice.answer(text, h, Mock()))
            self.assertIn("Memory is", voice.answer("say that again", h, Mock()))
            self.assertIn("Windows", voice.answer("check my windows version", h, Mock()))
            chat.assert_not_called()
            terminal.assert_not_called()

    def test_untrusted_plan_is_not_executable(self):
        with (
            patch("agent.complete", return_value={"checks": ["Get-Date"]}),
            patch("agent.terminal") as shell,
        ):
            self.assertEqual(computer.plan_status("why is my laptop slow"), [])
            shell.assert_not_called()

    def test_multi_tool_plan(self):
        with (
            patch("agent.complete", return_value={"checks": ["battery", "ram_usage"]}),
            patch("computer.battery", return_value="Plugged in."),
            patch("agent.terminal") as shell,
        ):
            out = []
            response = voice.answer("check my battery and memory", [], Mock(), out.append)
            self.assertIn("Plugged in.", response)
            self.assertIn("Memory is", response)
            self.assertEqual(out, ["Getting that."])
            shell.assert_not_called()

    def test_compound_readings_without_model(self):
        with patch("agent.complete") as plan:
            reply = voice.answer("check my cpu and ram", [], Mock())
            self.assertIn("CPU", reply)
            self.assertIn("Memory", reply)
            plan.assert_not_called()

    def test_natural_computer_operation_uses_review(self):
        with (
            patch("agent.terminal", return_value="Done.") as shell,
            patch("voice.generate") as chat,
        ):
            out = []
            self.assertEqual(
                voice.answer("create a folder on my desktop called work", [], Mock(), out.append),
                "Done.",
            )
            self.assertEqual(out, ["Getting that."])
            shell.assert_called_once()
            chat.assert_not_called()

    def test_specs_and_general_questions(self):
        self.assertIn("Windows", computer.inspect("how fast is my laptop"))
        self.assertIn("Windows", computer.observe("specs"))
        self.assertIsNone(computer.inspect("what is the difference between ram and storage"))

    def test_recognition_correction_is_specific_to_resources(self):
        self.assertEqual(computer.normalize("what's fusing my memory"), "what's using my memory")
        self.assertEqual(computer.normalize("what's fusing hydrogen"), "what's fusing hydrogen")

    def test_short_shell_commands(self):
        for text in ("whoami", "ls -la", "echo Hello", "netstat -ano", "Get\u2011Process"):
            self.assertTrue(is_code(text), text)
        self.assertFalse(is_code("I found 3 documents in Downloads."))
        self.assertFalse(is_code("An echo is reflected sound."))
