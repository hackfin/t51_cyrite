"""Events: the host's end of the debug link's EVENTS endpoint ([debug_link-07], dbg_event (not included)) -- the
board's interrupt lines as datagrams it sends unasked, so a host program can be the CPU of a system without one.

    ev = Events(Udp4("192.168.77.2", 0x8E8E))         # or Fx3(0x8E8E), UartLink(...).port(0x8E8E): any transport
    ev.arm(1)                                         # arm line 0 -> the levels now
    f = ev.wait(1.0)                                  # (fired, level, clock) or None
    ... serve the device, clear its interrupt ...
    ev.arm(f[0])                                      # the EOI: a line still high fires again at once

Level semantics: a fired line stays disarmed until it is armed again; a lost event is recovered by arming again
(`wait(timeout, rearm=mask)` does that by itself)."""
import random
import struct
import time

ARM, INFO, EVENT = 5, 4, 0x86
PORT, MAGIC = 0x8E8E, 0x5645384C          # "L8EV"


class Events:
    def __init__(self, transport, tries=5):
        self.t, self.tries, self.seq = transport, tries, random.randrange(256)
        self.pending = []                     # events that came while waiting for a reply

    def _ask(self, op, payload=b""):
        self.seq = (self.seq + 1) & 0xFF
        n = len(payload) // 4
        c = struct.pack("<BBHI", op, self.seq, n, 0) + payload
        for _ in range(self.tries):
            self.t.send(c)
            r = self.t.recv()
            while r is not None:
                if r[0] == EVENT:
                    self.pending.append(self._event(r))
                elif r[0] == (op | 0x80) and r[1] == self.seq:
                    if r[-1]:
                        raise IOError(f"events: op {op} refused")
                    body = r[4:-1]
                    return list(struct.unpack(f"<{len(body) // 4}I", body))
                r = self.t.recv()
        raise TimeoutError(f"no reply from the events endpoint ({self.tries} tries)")

    @staticmethod
    def _event(r):
        fired, level, clock = struct.unpack("<III", r[4:16])
        return fired, level, clock

    def arm(self, mask):
        """Arm the lines in `mask` (an EOI); the lines' levels now."""
        return self._ask(ARM, struct.pack("<I", mask & 0xFFFFFFFF))[0]

    def info(self):
        w = self._ask(INFO)
        if w[0] != MAGIC:
            raise IOError(f"not an events endpoint: {w[0]:#x}")
        return {"lines": w[1] & 0xFFFF, "version": w[1] >> 16}

    def wait(self, timeout=1.0, rearm=None):
        """The next event: (fired, level, clock); None after `timeout` -- with `rearm`, those lines are armed again
        first (a lost event: the ARM's levels tell, and a line still high fires anew).  The transport's own recv
        timeout is the polling step."""
        if self.pending:
            return self.pending.pop(0)
        end = time.time() + timeout
        while time.time() < end:
            r = self.t.recv()
            if r is not None and r[0] == EVENT:
                return self._event(r)
        if rearm:
            self.arm(rearm)
            if self.pending:
                return self.pending.pop(0)
        return None
