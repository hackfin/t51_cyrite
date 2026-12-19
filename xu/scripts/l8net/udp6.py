"""UDP over IPv6 link-local multicast, as `udp6 (not included)` speaks it.

`Udp6(iface, port)` is the real thing: an ordinary socket, no group membership, no fixed
port -- the target answers whoever spoke last ([system_net-02]).  `frame` / `parse_frame`
build and take apart WHOLE ethernet frames, for co-simulation, with the same arithmetic the
kernel applies (the checksum is verified)."""
import socket
import struct
from dataclasses import dataclass

GROUP = "ff02::1:8e8e"
GROUP_IP = socket.inet_pton(socket.AF_INET6, GROUP)
GROUP_MAC = bytes.fromhex("333300018e8e")
TARGET_MAC = bytes.fromhex("02004c380001")
TARGET_IP = socket.inet_pton(socket.AF_INET6, "fe80::4cff:fe38:1")


def checksum(src_ip: bytes, dst_ip: bytes, udp_header_and_payload: bytes) -> int:
    """UDP's checksum over IPv6's pseudo header (RFC 8200 §8.1); the header's own field zero."""
    data = src_ip + dst_ip + struct.pack("!IHBB", len(udp_header_and_payload), 0, 0, 17) + udp_header_and_payload
    if len(data) % 2:
        data += b"\x00"
    s = sum(struct.unpack(f"!{len(data) // 2}H", data))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    s = ~s & 0xFFFF
    return s or 0xFFFF


def frame(payload: bytes, src_mac: bytes, src_ip: bytes, sport: int, dst_mac: bytes, dst_ip: bytes, dport: int) -> bytes:
    """A whole ethernet frame (no FCS) around a datagram."""
    udp = struct.pack("!HHHH", sport, dport, 8 + len(payload), 0) + payload
    udp = udp[:6] + struct.pack("!H", checksum(src_ip, dst_ip, udp)) + udp[8:]
    ip6 = struct.pack("!IHBB", 0x60000000, len(udp), 17, 1) + src_ip + dst_ip
    return dst_mac + src_mac + b"\x86\xdd" + ip6 + udp


@dataclass
class Datagram:
    dst_mac: bytes
    src_mac: bytes
    src_ip: bytes
    dst_ip: bytes
    sport: int
    dport: int
    payload: bytes
    checksum_ok: bool
    lengths_ok: bool


def parse_frame(f: bytes):
    if len(f) < 62 or f[12:14] != b"\x86\xdd" or f[20] != 17:
        return None
    plen, = struct.unpack("!H", f[18:20])
    sport, dport, ulen, ck = struct.unpack("!HHHH", f[54:62])
    udp = f[54:]
    zeroed = udp[:6] + b"\x00\x00" + udp[8:]
    return Datagram(f[0:6], f[6:12], f[22:38], f[38:54], sport, dport, f[62:],
                    ck == checksum(f[22:38], f[38:54], zeroed), plen == len(udp) and ulen == len(udp))


class Udp6:
    """The host's end on a real interface.  `send(payload)` goes to the group; `recv()` is the
    target's unicast answer to THIS socket.  The first `hello()` makes this socket the peer."""

    def __init__(self, iface: str, port: int, timeout=None):
        self.idx, self.port = socket.if_nametoindex(iface), port
        s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_IF, self.idx)
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_LOOP, 0)
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_HOPS, 1)
        s.bind(("::", 0, 0, self.idx))
        s.settimeout(timeout)
        self.sock = s

    def hello(self):
        self.send(b"")                                       # an empty datagram: "answer me" ([system_net-02])

    def send(self, payload: bytes):
        self.sock.sendto(payload, (GROUP, self.port, 0, self.idx))

    def recv(self):
        try:
            data, _ = self.sock.recvfrom(4096)
            return data
        except socket.timeout:
            return None
