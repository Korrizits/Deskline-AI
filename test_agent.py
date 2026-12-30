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
                ("power shell list downloads", "PowerShell"),
                ("can you use command prompt list files", "CMD"),
                ("agent list files", "PowerShell"),
            ]:
                voice.answer(prompt, [], Mock())
                self.assertEqual(task.call_args.args[1], shell)

    def test_desktop_decision_per_step(self):
        with (
            patch(
                "agent.complete",
                side_effect=[dict(command="Get-Date"), dict(command="Get-Location")],
            ),
            patch("agent.approve", side_effect=[True, False]) as consent,
            patch("agent.run_command", return_value=(0, "today")) as run,
        ):
            agent.terminal("check the date and location", emit=Mock())
            self.assertEqual(consent.call_count, 2)
            self.assertEqual(run.call_count, 1)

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
