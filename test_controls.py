"""No real thread creation, calls or desktop prompts."""

from pathlib import Path
import unittest
import io
import struct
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
        self.assertEqual(config.find("reg").get("reg.1.label"), "Leon")
        self.assertEqual(config.find("bg").get("bg.color.selection"), "3,2")
        self.assertEqual(config.find("softkey").get("softkey.1.action"), "101$Tinvite$")
        self.assertTrue(config.find("bg").get("bg.color.bm.2.name").endswith("/deskline.bmp"))
        self.assertTrue(Path("deskline.jpg").read_bytes().startswith(b"\xff\xd8"))
        bmp = Path("deskline.bmp").read_bytes()
        self.assertEqual(bmp[:2], b"BM")

        self.assertEqual(struct.unpack_from("<iiHH", bmp, 18), (320, 240, 1, 24))
        with patch("sip.socket.socket"):
            line = sip.Line(Mock(), Mock())
            line.cid = "active"
            line.refresh()
            line.sock.sendto.assert_not_called()
            line.cid = None
            line.refresh()
            self.assertIn(b"Event: check-sync", line.sock.sendto.call_args.args[0])

    def test_wallpaper_delivery(self):
        handler = Mock(
            client_address=(provision.PHONE, 49152), path="/deskline.bmp", wfile=io.BytesIO()
        )
        provision.Provision.do_GET(handler)
        handler.send_response.assert_called_once_with(200)
        handler.send_header.assert_any_call("Content-Type", "image/bmp")
        self.assertEqual(handler.wfile.getvalue(), Path("deskline.bmp").read_bytes())
        handler.client_address = ("127.0.0.1", 49152)
        provision.Provision.do_GET(handler)
        handler.send_error.assert_called_once_with(403)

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
