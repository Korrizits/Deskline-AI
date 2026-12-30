"""Single phone only. Never serve DHCP on a shared LAN."""

import socket as s
import threading
from pathlib import Path
import re
from http.server import BaseHTTPRequestHandler, HTTPServer

HOST, PHONE = "192.168.247.1", "192.168.247.2"
MASTER = b'<?xml version="1.0"?><APPLICATION APP_FILE_PATH="sip.ld" CONFIG_FILES="deskline.cfg"/>'
CONFIG = b"""<?xml version="1.0"?>
<polycomConfig><reg reg.1.displayName="Deskline" reg.1.label="Leon"
 reg.1.address="100" reg.1.auth.userId="100" reg.1.server.1.address="192.168.247.1"
 reg.1.server.1.port="5060" reg.1.server.1.transport="UDPOnly"
 reg.1.server.1.register="1"/><dialplan dialplan.digitmap="101|xxx.T"/>
 <bg bg.background.enabled="1" bg.color.bm.2.name="http://192.168.247.1:8088/deskline.bmp" bg.color.selection="3,2"/>
 <ui ui.softkey.background="#0C515D" ui.softkey.text.color="#FFFFFF"
 ui.statusBar.background="#092438" ui.statusBar.text.color="#79FFE6"/>
 <feature feature.enhancedFeatureKeys.enabled="1"/>
 <softkey softkey.1.enable="1" softkey.1.label="Deskline" softkey.1.action="101$Tinvite$" softkey.1.use.idle="1" softkey.1.precede="1"/>
</polycomConfig>"""


class Provision(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.client_address[0] != PHONE:
            return self.send_error(403)
        if re.fullmatch("/[a-fA-F0-9]{12}[.]cfg", self.path):
            data = MASTER
        elif self.path == "/deskline.bmp":
            data = Path(__file__).with_name("deskline.bmp").read_bytes()
        elif self.path == "/deskline.jpg":
            data = Path(__file__).with_name("deskline.jpg").read_bytes()
        elif self.path == "/deskline.cfg":
            data = CONFIG
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header(
            "Content-Type",
            {"/deskline.bmp": "image/bmp", "/deskline.jpg": "image/jpeg"}.get(
                self.path, "application/xml"
            ),
        )
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def reply(packet):
    if packet[:3] != b"\x01\x01\x06" or packet[236:240] != b"\x63\x82\x53\x63":
        return
    opts = {}
    i = 240
    while i < len(packet) - 1:
        key = packet[i]
        if key == 255:
            break
        if not key:
            i += 1
            continue
        size = packet[i + 1]
        opts[key] = packet[i + 2 : i + 2 + size]
        i += 2 + size
    kind = {b"\x01": 2, b"\x03": 5}.get(opts.get(53))
    ip = s.inet_aton(HOST)
    if not kind or opts.get(54, ip) != ip:
        return
    url = b"http://192.168.247.1:8088"
    header = (
        b"\x02"
        + packet[1:10]
        + b"\x80\x00"
        + bytes(4)
        + s.inet_aton(PHONE)
        + ip
        + bytes(4)
        + packet[28:44]
        + bytes(192)
        + packet[236:240]
    )
    options = {
        53: bytes([kind]),
        54: ip,
        51: (3600).to_bytes(4, "big"),
        1: s.inet_aton("255.255.255.0"),
        160: url,
        66: url,
    }
    return header + b"".join(bytes([k, len(v)]) + v for k, v in options.items()) + b"\xff"


def serve():
    http = HTTPServer((HOST, 8088), Provision)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    with s.socket(s.AF_INET, s.SOCK_DGRAM) as sock:
        sock.setsockopt(s.SOL_SOCKET, s.SO_BROADCAST, 1)
        import ifaddr

        index = next(a.index for a in ifaddr.get_adapters() if any(i.ip == HOST for i in a.ips))
        sock.setsockopt(s.IPPROTO_IP, 28, 1)  # IP_IFLIST
        sock.setsockopt(s.IPPROTO_IP, 29, index)
        sock.bind(("", 67))

        while True:
            packet, addr = sock.recvfrom(2048)
            data = reply(packet)
            if data and addr[1] == 68:
                print("DHCP", packet[28:34].hex(), flush=True)
                sock.sendto(data, ("192.168.247.255", 68))


if __name__ == "__main__":
    serve()
