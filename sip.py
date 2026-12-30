"""One trusted handset, one SIP dialog, UDP and G.711 mu-law."""

import re
import secrets
import socket
import time
from provision import HOST, PHONE


def token():
    return secrets.token_hex(8)


def parse(raw):
    head, _, body = raw.decode("utf8", "replace").partition("\r\n\r\n")
    first, *lines = head.split("\r\n")
    fields = {}
    for line in lines:
        k, _, v = line.partition(":")
        fields.setdefault(k.lower(), v.strip())
    return first.split(), fields, body


def wire(first, headers, body=""):
    if body:
        headers["Content-Type"] = "application/sdp"
    headers["Content-Length"] = len(body.encode())
    return (
        first + "\r\n" + "".join(f"{k}: {v}\r\n" for k, v in headers.items()) + "\r\n" + body
    ).encode()


def sdp():
    return (
        f"v=0\r\no=Deskline 1 1 IN IP4 {HOST}\r\ns=Deskline\r\nc=IN IP4 {HOST}\r\n"
        "t=0 0\r\nm=audio 18000 RTP/AVP 0\r\na=rtpmap:0 PCMU/8000\r\na=ptime:20\r\na=sendrecv\r\n"
    )


def audio_port(body):
    match = re.search(r"(?m)^m=audio (\d+) RTP/AVP ([^\r\n]+)", body)
    if match and "0" in match[2].split() and 0 < int(match[1]) < 65536:
        return int(match[1])


class Line:
    def __init__(self, start, stop):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((HOST, 5060))
        self.start, self.stop = start, stop
        self.peer = (PHONE, 5060)
        self.contact = f"<sip:101@{HOST}:5060>"
        self.uri = f"sip:100@{PHONE}:5060"
        self.cid = None
        self.cache = {}
        self.rejected = {}
        self.outgoing = False
        self.active = False

    def send(self, data):
        self.sock.sendto(data, self.peer)

    def request(self, method, *, rejected=False):
        return wire(
            f"{method} {self.uri} SIP/2.0",
            {
                "Via": f"SIP/2.0/UDP {HOST}:5060;branch=z9hG4bK"
                + (self.branch if method in ("INVITE", "CANCEL") or rejected else token()),
                "Max-Forwards": 70,
                "From": self.local,
                "To": self.remote,
                "Call-ID": self.cid,
                "CSeq": f"{2 if method == 'BYE' else 1} {method}",
                "Contact": self.contact,
                "Allow": "INVITE, ACK, CANCEL, OPTIONS, BYE",
            },
            sdp() if method == "INVITE" else "",
        )

    def refresh(self):
        """Ask the registered handset to re-read its provisioning file when idle."""
        if self.cid:
            return
        self.send(
            wire(
                f"NOTIFY {self.uri} SIP/2.0",
                {
                    "Via": f"SIP/2.0/UDP {HOST}:5060;branch=z9hG4bK" + token(),
                    "Max-Forwards": 70,
                    "From": self.contact + ";tag=" + token(),
                    "To": f"<sip:100@{HOST}>",
                    "Contact": self.contact,
                    "Call-ID": token(),
                    "CSeq": "1 NOTIFY",
                    "Event": "check-sync",
                    "Subscription-State": "terminated;reason=timeout",
                },
            )
        )

    def ring(self, message):
        if self.cid:
            raise RuntimeError("Cannot replace an active call")
        self.outgoing = True
        self.cid, self.branch = token(), token()
        self.local = f'"Deskline" {self.contact};tag={token()}'
        self.remote = f"<sip:100@{HOST}>"
        self.message = message
        self.invite = self.request("INVITE")
        self.deadline = time.monotonic() + 32
        self.retry = 0
        self.tick()
        print("Calling handset", flush=True)

    def tick(self):
        now = time.monotonic()
        if self.cid and not self.active:
            if now > self.deadline:
                self.send(self.request("CANCEL"))
                self.end()
            elif now >= self.retry:
                self.send(self.invite)
                self.retry = now + 1

    def end(self):
        self.stop()
        self.outgoing = False
        self.cid = None
        self.active = False
        print("Call ended", flush=True)

    def receive(self):
        raw, addr = self.sock.recvfrom(16384)
        if addr[0] != PHONE:
            return
        parts, h, body = parse(raw)
        if len(parts) < 2 or not all(h.get(k) for k in ("call-id", "cseq", "to")):
            return
        method = parts[0]
        if method != "SIP/2.0" and not all(h.get(k) for k in ("from", "via")):
            return
        if method == "REGISTER" and "contact" not in h:
            return
        cid = h["call-id"]
        print(method, parts[1], h["cseq"], flush=True)
        if method == "SIP/2.0":
            if h["cseq"] != "1 INVITE" or not re.fullmatch("[1-6][0-9]{2}", parts[1]):
                return
            now = time.monotonic()
            self.rejected = {k: v for k, v in self.rejected.items() if v[0] > now}
            if cid in self.rejected and int(parts[1]) >= 300:
                self.sock.sendto(self.rejected[cid][1], addr)
                return
            if cid != self.cid or not self.outgoing:
                return
            code = int(parts[1])
            self.retry = float("inf")
            if code < 200:
                return
            self.remote = h["to"]
            ack = self.request("ACK", rejected=code >= 300)
            self.send(ack)
            if code >= 300:
                # The same INVITE transaction may be retried after our first ACK is lost.
                self.rejected[cid] = (now + 32, ack)
                self.end()
            elif not self.active:
                port = audio_port(body)
                if not port:
                    self.send(self.request("BYE"))
                    self.end()
                    return
                self.active = True
                self.start(port, self.message, callback=True)
            return
        if method == "ACK":
            return
        key = (cid, h["cseq"])
        if key in self.cache:
            self.sock.sendto(self.cache[key], addr)
            return
        to = h["to"]
        if ";tag=" not in to:
            to += ";tag=" + token()
        headers = {
            "Via": h["via"],
            "From": h["from"],
            "To": to,
            "Call-ID": cid,
            "CSeq": h["cseq"],
            "Contact": self.contact,
            "Allow": "INVITE, ACK, CANCEL, OPTIONS, BYE",
        }
        status, payload = "200 OK", ""
        begin = None
        if method == "REGISTER":
            if not self.cid:
                self.peer = addr
                self.uri = f"sip:100@{PHONE}:{addr[1]}"
            expires = "0" if h.get("expires") == "0" or "expires=0" in h["contact"] else "300"
            headers["Contact"] = h["contact"].split(";expires=")[0] + ";expires=" + expires
            headers["Expires"] = expires
        elif method == "INVITE":
            port = audio_port(body)
            if self.cid and cid != self.cid:
                status = "486 Busy Here"
            elif not port:
                status = "488 Not Acceptable Here"
            else:
                self.cid, self.local, self.remote, self.peer = cid, to, h["from"], addr
                self.active = True
                payload = sdp()
                begin = port
        elif method in ("BYE", "CANCEL"):
            if self.cid == cid:
                self.end()
            else:
                status = "481 Call Does Not Exist"
        elif method not in ("OPTIONS", "NOTIFY"):
            status = "405 Method Not Allowed"
        data = wire("SIP/2.0 " + status, headers, payload)
        if len(self.cache) > 100:
            self.cache.clear()
        self.cache[key] = data
        self.sock.sendto(data, addr)
        if begin:
            self.start(begin, "Hi, how can I help?")
