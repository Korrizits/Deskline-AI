"""No real thread creation, calls or desktop prompts."""

from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from xml.etree import ElementTree
import attention
import provision
import sip
import t3_bridge


class PhoneControls(unittest.TestCase):
    def test_hangup(self):
        for text in (
            "hang up",
            "please hang up",
            "can you hang up for me",
            "end this call",
            "deskline goodbye",
            "thank you goodbye",
        ):
            self.assertTrue(attention.HANGUP.fullmatch(text), text)
        for text in ("don't hang up", "how do i hang up", "thank you", "remind me to hang up"):
            self.assertFalse(attention.HANGUP.fullmatch(text))

    def test_config(self):
        config = ElementTree.fromstring(provision.CONFIG)
        self.assertEqual(config.find("reg").get("reg.1.address"), "100")
        self.assertEqual(config.find("softkey").get("softkey.1.action"), "101$Tinvite$")
        self.assertTrue(config.find("bg").get("bg.color.bm.1.name").endswith("/deskline.jpg"))
        self.assertTrue(Path("deskline.jpg").read_bytes().startswith(b"\xff\xd8"))
        with patch("sip.socket.socket"):
            line = sip.Line(Mock(), Mock())
            line.cid = "active"
            line.refresh()
            line.sock.sendto.assert_not_called()
            line.cid = None
            line.refresh()
            self.assertIn(b"Event: check-sync", line.sock.sendto.call_args.args[0])

    def test_submission(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(t3_bridge, "LAST", Path(tmp) / "last"),
            patch("t3_bridge.threads", return_value=[]) as rows,
            patch("t3_bridge.run", return_value="ok") as run,
            patch("agent.approve", return_value=False) as approve,
        ):
            self.assertIn("skipped", t3_bridge.respond("ask t three code to run tests"))
            run.assert_not_called()
            approve.return_value = True
            self.assertIn("Sent", t3_bridge.respond("ask t3 code to run tests"))
            self.assertEqual(run.call_args.kwargs["message"], "run tests")
            self.assertNotIn("run tests", run.call_args.args)
            rows.return_value = [
                dict(title=t3_bridge.LAST.read_text(), threadId="task-42", status="running")
            ]
            self.assertIn("running", t3_bridge.respond("t 3 status"))
            t3_bridge.respond("tell t3 code follow up with check formatting")
            run.assert_called_with("send", "task-42", "-", message="check formatting")
            self.assertIsNone(t3_bridge.respond("take a note about t3 code"))

    def test_offline(self):
        with (
            patch("t3_bridge.threads", return_value=[]),
            patch("t3_bridge.Path.exists", return_value=True),
            patch("agent.approve") as approval,
        ):
            self.assertIn("offline", t3_bridge.respond("use t3 code to update documentation"))
            approval.assert_not_called()
