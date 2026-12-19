"""SpwTunnel: the host's end of the debug link over SpaceWire through a TUNNEL ([debug_spwdbg-05]): a board's
`spw_dgram_host` sits on another transport's endpoint SPW_TUNNEL_PORT (0x8E80); a datagram to it is the SpaceWire
board's port (2 bytes, little endian) and the payload, and what comes back from it is the source port and the payload.
`.port(p)` is the one face of [debug_link-05] for the SpaceWire board's port p:

    m = EthMaster(SpwTunnel(Jtag(SPW_TUNNEL_PORT)).port(0x8E92))      # bus 0 behind the SpaceWire link"""
import struct

SPW_TUNNEL_PORT = 0x8E80


class SpwTunnel:
    """one tunnel face (`send` / `recv` of the carrying transport); the datagrams of every SpaceWire port through it,
    each kept for its port until asked for"""

    def __init__(self, face):
        self.face, self.held = face, {}

    def write(self, port: int, payload: bytes):
        self.face.send(struct.pack("<H", port) + bytes(payload))

    def take(self, port: int):
        if self.held.get(port):
            return self.held[port].pop(0)
        while True:
            d = self.face.recv()
            if d is None:
                return None
            if len(d) < 2:                                  # (no port: nothing the board sends)
                continue
            p = struct.unpack("<H", d[:2])[0]
            if p == port:
                return d[2:]
            self.held.setdefault(p, []).append(d[2:])

    def port(self, p: int):
        return SpwPort(self, p)


class SpwPort:
    """[debug_link-05]'s face for one port of the SpaceWire board: what `EthMaster` takes"""

    def __init__(self, tunnel: SpwTunnel, port: int):
        self.t, self.p = tunnel, port

    def hello(self):
        self.send(b"")

    def send(self, payload: bytes):
        self.t.write(self.p, payload)

    def recv(self):
        return self.t.take(self.p)
