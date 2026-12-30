"""Offline checks. Run with the installed environment while llama.cpp is running."""
import unittest
from unittest.mock import Mock, patch
import socket
import time

import provision
import sip
import voice


class PhoneTests(unittest.TestCase):
    def test_lease(self):
        packet = b'\x01\x01\x06'+bytes(233)+bytes.fromhex('63825363350101ff')
        offer = provision.reply(packet)
        self.assertEqual(offer[16:20],socket.inet_aton(provision.PHONE))
        self.assertIn(b'http://192.168.247.1:8088',offer)
        self.assertIsNone(provision.reply(b'bad'))

    def test_codec(self):
        self.assertEqual(sip.audio_port(sip.sdp()),18000)
        self.assertIsNone(sip.audio_port('m=audio 2222 RTP/AVP 8\r\n'))

    def test_outgoing_dialog(self):
        with patch('sip.socket.socket') as sock:
            start,stop = Mock(),Mock()
            line = sip.Line(start,stop)
            line.ring('Reminder')
            transport = sock.return_value
            self.assertTrue(transport.sendto.call_args.args[0].startswith(b'INVITE '))
            headers = {'Call-ID':line.cid,'CSeq':'1 INVITE','To':'<sip:100@phone>;tag=abc'}
            transport.recvfrom.return_value = (sip.wire('SIP/2.0 200 OK',headers,sip.sdp()),line.peer)
            line.receive()
            line.receive()
            start.assert_called_once_with(18000,'Reminder')
            self.assertTrue(transport.sendto.call_args.args[0].startswith(b'ACK '))


class VoiceTests(unittest.TestCase):
    def test_commands(self):
        with patch('voice.subprocess.Popen') as launch:
            for app in ('calculator','notepad'):
                text = voice.recognize(voice.speak('open '+app))
                self.assertEqual(text,'open '+app)
                self.assertEqual(voice.answer(text,[],Mock()),'Opening '+app)
            self.assertEqual(launch.call_count,2)
            with patch('voice.generate',return_value='No'):
                voice.answer('open calculator and run a command',[],Mock())
            self.assertEqual(launch.call_count,2)

    def test_callbacks(self):
        schedule = Mock()
        for phrase in ('call me in ten seconds','call me back in ten seconds',
                       'call me in ten seconds to check the oven'):
            text = voice.recognize(voice.speak(phrase))
            result = voice.answer(text,[],schedule)
            self.assertIn('I will call you',result)
            self.assertEqual(schedule.call_args.args[0],10)
        self.assertEqual(schedule.call_args.args[1],'check the oven')
        voice.answer('call me in 21 hours',[],schedule)
        self.assertEqual(schedule.call_count,3)

    def test_conversation(self):
        for phrase in ('what time is it','what can you do','what is the capital of france'):
            start = time.monotonic()
            text = voice.recognize(voice.speak(phrase))
            self.assertEqual(text,phrase)
            reply = voice.answer(text,[],Mock())
            self.assertGreater(len(voice.speak(reply)),800)
            print(phrase,round(time.monotonic()-start,2),'seconds')
        self.assertIn('paris',reply.lower())


if __name__ == '__main__':
    unittest.main()
