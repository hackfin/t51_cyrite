"""EthMaster: a host program's hands on a system's bus ([system_net-05], use/prelude/net/
eth_master (not included)) -- what JTAG-AXI is on a cable, on a datagram.

    m = EthMaster(Udp4("192.168.77.2", 0x8E92, timeout=0.2))
    m.write(0x100, [1, 2, 3]);  m.read(0x100, 3)

A datagram may be lost: a command is repeated with the SAME seq until its reply comes (a
repeated write is answered without being performed again)."""
import random
import struct

READ, WRITE, WRITEB, INFO = 1, 2, 3, 4     # WRITEB: n BYTES at any address ([system_net-05]); READ / WRITE are words, word aligned;
                                           # INFO: the bus's 16 words ([debug_ethdbg-10])
MAGIC, BASE_PORT = 0x4244384C, 0x8E92      # "L8DB"; bus k at BASE_PORT + 4 k ([debug_ethdbg-09])


class BusError(Exception):
    pass


def command(op: int, seq: int, at: int, n: int, words=(), data=b"") -> bytes:
    return struct.pack("<BBHI", op, seq & 0xFF, n, at & 0xFFFFFFFF) + b"".join(struct.pack("<I", w & 0xFFFFFFFF) for w in words) + bytes(data)


def parse_reply(r: bytes):
    """(op, seq, words, err) of a reply payload."""
    op, seq, n = struct.unpack("<BBH", r[:4])
    body = r[4:-1]
    return op & 0x7F, seq, list(struct.unpack(f"<{len(body) // 4}I", body)), bool(r[-1])


class EthMaster:
    # the most words a command carries: ONE 1500-byte frame (MTU 1500: 1472 bytes of UDP payload, 8 of the command's
    # header -- the reply's 4 and its `err` byte are 5 -- so (1472 - 8) / 4 = 366, [system_net-05])
    MAXW = 366

    def __init__(self, transport, tries=5, win=4):
        # the seq starts at RANDOM: the target takes a write with the last write's seq, address and length as a repeat, and two
        # programs in turn that both started at 0 sent the same seq (system_net-05b)
        self.t, self.seq, self.tries = transport, random.randrange(256), tries
        self.WIN = win                                  # 1: stop and wait, for a target built before [system_net-05c]

    def _do(self, op, at, n, words=(), data=b""):
        self.seq = (self.seq + 1) & 0xFF
        c = command(op, self.seq, at, n, words, data)
        for _ in range(self.tries):
            self.t.send(c)
            r = self.t.recv()
            while r is not None:
                rop, rseq, rwords, err = parse_reply(r)
                if rop == op and rseq == self.seq:
                    if err:
                        raise BusError(f"{ {READ: 'read', WRITE: 'write', WRITEB: 'byte write', INFO: 'info'}[op] } of {n} at {at:#x} refused")
                    return rwords
                r = self.t.recv()                      # an old reply: keep listening
        raise TimeoutError(f"no reply from the target ({self.tries} tries)")

    def read(self, at: int, n: int = 1):
        if n > self.MAXW:
            raise ValueError(f"a read of {n} words does not fit one frame (MAXW {self.MAXW}): read_many")
        return self._do(READ, at, n)

    def write(self, at: int, words):
        words = list(words)
        if len(words) > self.MAXW:
            raise ValueError(f"a write of {len(words)} words does not fit one frame (MAXW {self.MAXW}): write_many")
        self._do(WRITE, at, len(words), words)

    # A WINDOW OF COMMANDS ([system_net-05c]): up to WIN in flight, each its own seq, the replies matched by seq; a
    # timeout sends every unanswered one again with ITS seq (the target answers a repeated write from its memory)
    WIN = 4

    def _many(self, cmds):
        out, pend, nxt = [None] * len(cmds), {}, 0             # pend: seq -> [index, bytes, tries, op, at, n]
        while nxt < len(cmds) or pend:
            while nxt < len(cmds) and len(pend) < self.WIN:
                self.seq = (self.seq + 1) & 0xFF
                op, at, n, words = cmds[nxt]
                c = command(op, self.seq, at, n, words)
                pend[self.seq] = [nxt, c, 0, op, at, n]
                self.t.send(c)
                nxt += 1
            r = self.t.recv()
            if r is None:
                for e in pend.values():
                    e[2] += 1
                    if e[2] > self.tries:
                        raise TimeoutError(f"no reply from the target ({self.tries} tries)")
                    self.t.send(e[1])
                continue
            rop, rseq, rwords, err = parse_reply(r)
            e = pend.get(rseq)
            if e is None or rop != e[3]:
                continue                                            # an old reply, or a repeat's second answer
            if err:
                raise BusError(f"{'read' if e[3] == READ else 'write'} of {e[5]} at {e[4]:#x} refused")
            out[e[0]] = rwords
            del pend[rseq]
        return out

    def write_many(self, at: int, words):
        """a run of words of any length: MAXW-word commands, WIN of them in flight"""
        words = list(words)
        self._many([(WRITE, at + 4 * k, len(words[k:k + self.MAXW]), words[k:k + self.MAXW]) for k in range(0, len(words), self.MAXW)])

    def read_many(self, at: int, n: int):
        r = self._many([(READ, at + 4 * k, min(self.MAXW, n - k), ()) for k in range(0, n, self.MAXW)])
        return [w for part in r for w in part]

    def info(self):
        """the 16 words the bus's master was built with ([debug_ethdbg-10])"""
        return self._do(INFO, 0, 16)

    def write_bytes(self, at: int, data):
        """n bytes at ANY address, one burst on the target's byte view (the strobes derived): a single byte included"""
        data = bytes(data)
        self._do(WRITEB, at, len(data), data=data)


def describe(words):
    """INFO's 16 words as a dict: bus, count, version, name, windows ([debug_ethdbg-10])"""
    if len(words) != 16 or words[0] != MAGIC:
        raise ValueError("not a debug link's INFO")
    name = b"".join(w.to_bytes(4, "little") for w in words[2:4]).rstrip(b"\0").decode("ascii", "replace")
    wins = [(words[4 + 2 * i], words[5 + 2 * i]) for i in range(6) if words[5 + 2 * i] != 0]
    return {"bus": words[1] & 0xFF, "count": (words[1] >> 8) & 0xFF, "version": words[1] >> 16, "name": name, "windows": wins}


def discover(sock_for, tries=20):
    """THE BOARD's BUSES from its address alone ([debug_ethdbg-09]): INFO on BASE_PORT for the count, then on every
    bus's port.  `sock_for(port)` makes a transport to that port (`lambda p: Udp4(ip, p, timeout=0.5)`)."""
    first = describe(EthMaster(sock_for(BASE_PORT), tries=tries).info())
    out = []
    for k in range(first["count"]):
        port = BASE_PORT + 4 * k
        d = first if k == 0 else describe(EthMaster(sock_for(port), tries=tries).info())
        d["port"] = port
        out.append(d)
    return out
