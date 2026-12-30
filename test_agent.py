import unittest
from unittest.mock import patch, Mock
import agent
import voice


class AgentTests(unittest.TestCase):
    def test_denied_command_never_runs(self):
        with patch("agent.approve", return_value=False), patch("agent.run_command") as run:
            agent.terminal("Get-Date", exact=True)
            run.assert_not_called()

    def test_voice_shell_selection(self):
        with patch("agent.terminal", return_value="ok") as task:
            for prompt, shell in [
                ("power shell check my environment", "PowerShell"),
                ("can you use command prompt list files", "CMD"),
                ("agent check my environment", "PowerShell"),
            ]:
                voice.answer(prompt, [], Mock())
                self.assertEqual(task.call_args.args[1], shell)

    def test_single_review_for_complete_plan(self):
        with (
            patch(
                "agent.complete",
                side_effect=[dict(commands=["Get-Date", "Get-Location"]), "Today is Friday."],
            ),
            patch("agent.approve", return_value=True) as consent,
            patch("agent.run_command", return_value=(0, "today")) as run,
        ):
            emit = Mock()
            answer = voice.answer("agent check the date and location", [], Mock(), emit)
            emit.assert_called_once_with("Getting that.")
            consent.assert_called_once()
            self.assertIn("Get-Date", consent.call_args.args[2])
            self.assertIn("Get-Location", consent.call_args.args[2])
            self.assertEqual(run.call_count, 2)
            self.assertEqual(answer, "Today is Friday.")

    def test_builtin_status_skips_review(self):
        with patch("agent.approve") as consent:
            self.assertIn("CPU usage", voice.answer("powershell check cpu usage", [], Mock()))
            consent.assert_not_called()

    def test_no_spoken_command(self):
        self.assertNotIn("Get-Date", agent.spoken_result("I ran Get-Date.", ["Get-Date"]))

    def test_first_error_stops_plan(self):
        with (
            patch("agent.complete", return_value=dict(commands=["dir", "ver"])),
            patch("agent.approve", return_value=True),
            patch("agent.run_command", return_value=(1, "secret output")) as run,
        ):
            answer = agent.terminal("check", emit=Mock())
            run.assert_called_once()
            self.assertNotIn("secret", answer)

    def test_cancel_after_review(self):
        with patch("agent.approve", return_value=True), patch("agent.run_command") as run:
            with self.assertRaises(InterruptedError):
                agent.terminal("Get-Date", cancelled=Mock(side_effect=[False, True]), exact=True)
            run.assert_not_called()

    def test_search_does_not_invoke_shell(self):
        with (
            patch("online.search_results", return_value=[("example.com", "run a command")]),
            patch("agent.complete", return_value="An answer."),
            patch("agent.terminal") as task,
        ):
            answer = voice.answer("search the web for test", [], Mock())
            self.assertIn("example.com", answer)
            task.assert_not_called()

    def test_ordinary_question_never_proposes_shell(self):
        with patch("agent.terminal") as task, patch("voice.generate", return_value="ok"):
            voice.answer("what is powershell", [], Mock())
            task.assert_not_called()

    def test_unapproved_exact_command(self):
        with patch("agent.approve") as consent, patch("agent.run_command") as run:
            agent.terminal("Get-Date\u202e", exact=True)
            consent.assert_not_called()
            run.assert_not_called()
