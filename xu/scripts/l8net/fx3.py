"""Datagram ports on the FX3's packet pipe ([system_net-08], fx3_dgram (not included)): a USB
transfer is a frame of 16-bit words -- the port, the payload's byte count, the bytes two a word."""
import struct


def fx3_frame(port: int, payload: bytes) -> bytes:
    """The transfer's bytes (words little endian)."""
    body = payload + (b"\x00" if len(payload) % 2 else b"")
    return struct.pack("<HH", port, len(payload)) + body


def parse_fx3(frame: bytes):
    """(port, payload) of a transfer, or None."""
    if len(frame) < 4:
        return None
    port, n = struct.unpack("<HH", frame[:4])
    if len(frame) < 4 + n:
        return None
    return port, frame[4:4 + n]


class Fx3:
    """The host's end of ONE PORT through fx3_proxy.py ([debug_fx3-04]), which owns the USB interface: the same
    `send(payload)` / `recv()` as `Udp4`, so `EthMaster`, `Events` and the bridge's `System` do not care which cable
    they are on.  A datagram to the proxy is the port (2 bytes, little endian) and the payload; it answers so."""

    def __init__(self, port: int, proxy=("127.0.0.1", 0x8EF3), timeout=0.5):
        import socket
        self.port, self.proxy = port, proxy
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(timeout)

    def hello(self):
        self.send(b"")

    def send(self, payload: bytes):
        self.sock.sendto(struct.pack("<H", self.port) + bytes(payload), self.proxy)

    def recv(self):
        import socket
        while True:
            try:
                d = self.sock.recvfrom(4096)[0]
            except socket.timeout:
                return None
            if len(d) >= 2 and struct.unpack("<H", d[:2])[0] == self.port:
                return d[2:]
