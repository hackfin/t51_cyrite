#!/usr/bin/env python3
"""pdsim51.py -- the target side of sdcdb -mt51 (spec/debug.md G7.2, G8)

  sdcdb -mt51 [-port N] prog  ──TCP 127.0.0.1:N, text──▶  pdsim51.py  ──Backend──▶  simulator | board

usage: pdsim51.py [-r PORT] [--once] [--sys] [prog.ihx]
       pdsim51.py [-r PORT] [--once] --backend MODULE[:ARG]

  -r PORT, --port PORT  TCP port on 127.0.0.1 (9756, sdcdb's default; 0 = any free one, printed)
  --once                end when the debugger disconnects
  --sys                 simulator with the SoC's peripherals (sw/sim/t51sys.py) instead of the bare core
  --backend MODULE      MODULE.open_backend(ARG) gives the Backend (the board: --backend pddbg:...)
  -P                    ignored (sdcdb passes it to its simulators)

Addresses
  rom   linear code address: bank << 16 | addr16, bank 0 below 8000h, CBL in the window 8000h-FFFFh
  xram  linear data address (the DDR offset), 32 bits
  iram  00h-FFh,  sfr  80h-FFh

Commands, one a line; an answer is text and a 0 byte (the prompt):
  di A B | ds A B | dx A B | dump rom|iram|xram|sfr A B | dump BIT     rows "0xADDR b b b b b b b b text",
                                                                        ?? = byte not known
  set mem rom|iram|xram|sfr A V...     set bit BIT V
  pc [ADDR]        -> "PC= 0xADDR"
  break A | clear A | tbreak A | info breakpoints
  file "PROG.ihx"  load      reset | res
  step | next | run | until A SP      -> "Stop at 0xPC: (step|break|user|exit|error) TEXT"
       next: over a call.  until: stop at A when SP <= SP' (so not in a deeper recursion).
  stop             while the program runs: its command answers (user), then stop answers
  stepi 0|1        interrupts while stepping: masked (0, the default) or taken
  quit
"""
import argparse
import importlib
import os
import select
import shlex
import socket
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


class BackendError(Exception):
    """an operation the target cannot do; the text goes to the user"""


class Backend:
    """What the server needs from a target. The target is held whenever run() is not active.

    read() gives None for a byte the target does not know (the board's shadow of the internal RAM).
    After run() the server calls poll() until it gives a stop, with stop() in between on a user's request.
    A stop is (why, text): why = 'break' | 'user' | 'exit' | 'error'; 'step' also counts as no reason.
    """
    name = '?'
    max_breaks = None                  # break points the target has (None: any number); the server keeps
                                       # one of them for next / until

    def load(self, path):
        """program PATH (.ihx) into the target, or check that it is there; then as reset()"""
        raise NotImplementedError

    def reset(self):
        """reset the core and hold it at pc 0"""
        raise NotImplementedError

    def read(self, space, addr, n):
        """n bytes of 'rom' | 'iram' | 'xram' | 'sfr' as a list of int or None"""
        raise NotImplementedError

    def write(self, space, addr, data):
        raise NotImplementedError

    def get_pc(self):
        """linear code address of the next instruction"""
        raise NotImplementedError

    def set_pc(self, addr):
        raise NotImplementedError

    def set_breaks(self, addrs):
        """the complete set of break points, linear code addresses; a run stops before executing one"""
        raise NotImplementedError

    def step(self, irq=False):
        """one instruction, whatever break point is on it; irq: interrupts may be taken -> None or a stop"""
        raise NotImplementedError

    def run(self):
        """let the program run; returns at once"""
        raise NotImplementedError

    def poll(self):
        """-> None while it runs, else the stop; waits at most some 10 ms"""
        raise NotImplementedError

    def stop(self):
        """hold at the next instruction boundary; poll() then gives 'user'"""
        raise NotImplementedError

    def close(self):
        pass


class SimBackend(Backend):
    """the instruction-set simulator of toolchain/sdcc/test, or with the SoC's peripherals"""
    SLICE = 5000                       # instructions between two looks at the socket

    def __init__(self, sysmodel=False):
        sys.path.insert(0, os.path.join(HERE, '..', 'test'))
        sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'xu', 'sw', 'sim'))
        self.base = importlib.import_module('t51sim_seg')
        self.cls = importlib.import_module('t51sys').Sys if sysmodel else self.base.T51
        self.name = 'simulator t51sys' if sysmodel else 'simulator t51sim_seg'
        self.image = bytearray(b'\xff' * 0x10000)
        self.breaks = frozenset()
        self.want_stop = False
        self.reset()

    def load(self, path):
        self.image = self.base.load_ihx(path)
        self.reset()

    def reset(self):
        # data memory keeps its content, as in the hardware
        old = getattr(self, 'm', None)
        self.m = self.cls(self.image)
        if old is not None:
            self.m.xmem = old.xmem

    def read(self, space, addr, n):
        m = self.m
        if space == 'rom':
            return [m.code[a] if a < len(m.code) else 0xFF for a in range(addr, addr + n)]
        if space == 'xram':
            return [m.xrd(a & 0xFFFFFFFF) for a in range(addr, addr + n)]
        mem = m.iram if space == 'iram' else m.sfr
        return [mem[a] if a < 256 else None for a in range(addr, addr + n)]

    def write(self, space, addr, data):
        m = self.m
        for a, v in enumerate(data, addr):
            if space == 'rom':
                m.code[a] = v
            elif space == 'xram':
                m.xwr(a, v)
            elif a > 255:
                raise BackendError('address 0x%x outside %s' % (a, space))
            elif space == 'iram':
                m.iram[a] = v
            else:
                m.wr_dir(a, v)

    def get_pc(self):
        pc = self.m.pc
        return self.m.sfr[self.base.CBL] << 16 | pc if pc >= 0x8000 else pc

    def set_pc(self, addr):
        self.m.pc = addr & 0xFFFF
        if addr & 0x8000:
            self.m.sfr[self.base.CBL] = addr >> 16

    def set_breaks(self, addrs):
        self.breaks = frozenset(addrs)
        self.low = frozenset(a & 0xFFFF for a in addrs)

    def why(self):
        return ('exit', str(self.m.exit)) if self.m.exit is not None else None

    def step(self, irq=False):
        if self.why():
            return self.why()
        try:
            if irq:
                self.m.check_irq()
            self.m.step()
        except self.base.SimError as e:
            return 'error', str(e)
        return self.why()

    def run(self):
        self.want_stop = False

    def poll(self):
        m = self.m
        low, breaks = self.low, self.breaks
        try:
            for _ in range(self.SLICE):
                if m.exit is not None:
                    return self.why()
                m.check_irq()
                if m.pc in low and self.get_pc() in breaks:
                    return 'break', ''
                if self.want_stop:
                    return 'user', ''
                m.step()
        except self.base.SimError as e:
            return 'error', str(e)
        if hasattr(m, 'emac'):
            m.emac.poll()
        return None

    def stop(self):
        self.want_stop = True


class Server:
    SPACES = ('rom', 'iram', 'xram', 'sfr')

    def __init__(self, be, log=None):
        self.be = be
        self.user = []                 # break points of the debugger
        self.tmp = set()               # those of tbreak
        self.irq = False
        self.buf = b''
        self.conn = None
        self.log = log
        be.set_breaks(())

    # ---- the line
    def getline(self, wait):
        """next command, None: none yet (wait=False) or the debugger is gone (wait=True)"""
        while b'\n' not in self.buf:
            if not wait and not select.select([self.conn], [], [], 0)[0]:
                return None
            try:
                d = self.conn.recv(4096)
            except ConnectionError:
                d = b''
            if not d:
                if wait:
                    return None
                raise EOFError
            self.buf += d
        line, self.buf = self.buf.split(b'\n', 1)
        return line.decode('latin-1').strip()

    def answer(self, text):
        if self.log:
            self.log.write('  %s\n' % text.rstrip().replace('\n', '\n  '))
        self.conn.sendall(text.encode('latin-1', 'replace') + b'\0')

    def serve(self, conn):
        self.conn, self.buf = conn, b''
        self.answer('pdsim51: %s\n' % self.be.name)
        try:
            while True:
                line = self.getline(True)
                if line is None or line in ('quit', 'q'):
                    return
                if self.log:
                    self.log.write('> %s\n' % line)
                try:
                    text = self.command(line)
                except (BackendError, NotImplementedError) as e:
                    text = 'Error: %s\n' % (e or 'not supported by this target')
                except (ValueError, IndexError, OSError) as e:
                    text = 'Error: %s: %s\n' % (line[:60], e)
                self.answer(text)
        except (EOFError, ConnectionError):
            return

    # ---- moving
    def go(self, extra=()):
        """run from here, also from a break point, until a stop"""
        be = self.be
        targets = set(self.user) | set(extra)
        be.set_breaks(targets)
        st = None
        if be.get_pc() in targets:
            st = be.step(self.irq)
            if st is None and be.get_pc() in targets:
                return 'break', ''
        if st is None:
            be.run()
            while st is None:
                st = be.poll()
                if st is None:
                    try:
                        line = self.getline(False)
                    except EOFError:
                        line = 'stop'
                    if line is not None:
                        # any command stops a running program (only "stop" is expected); it is then
                        # executed and answered after this one
                        self.buf = line.encode('latin-1') + b'\n' + self.buf
                        be.stop()
                        while st is None:
                            st = be.poll()
        return st

    def until(self, addr, sp):
        while True:
            st = self.go([addr])
            if st[0] != 'break':
                return st
            pc = self.be.get_pc()
            if pc in self.user:
                return st
            if pc == addr and self.sfr(0x81) <= sp:
                return 'step', ''

    def sfr(self, a):
        v = self.be.read('sfr', a, 1)[0]
        if v is None:
            raise BackendError('SFR 0x%02x is not known' % a)
        return v

    def next(self):
        pc = self.be.get_pc()
        op = self.be.read('rom', pc, 1)[0]
        n = 3 if op == 0x12 else 2 if op & 0x1F == 0x11 else 0
        if not n:
            return self.be.step(self.irq)
        return self.until(pc + n, self.sfr(0x81))

    def report(self, st):
        pc = self.be.get_pc()
        why, text = st or ('step', '')
        if why == 'break' and pc in self.tmp:
            self.tmp.discard(pc)
            self.user.remove(pc)
        return 'Stop at 0x%06x: (%s) %s\n' % (pc, why, text)

    # ---- memory
    def rows(self, space, lo, hi):
        if hi < lo or hi - lo > 0xFFFF:
            raise ValueError('bad range')
        data = self.be.read(space, lo, hi - lo + 1)
        out = []
        for i in range(0, len(data), 8):
            row = data[i:i + 8]
            out.append('0x%06x %s %s\n' % (
                lo + i, ' '.join('??' if b is None else '%02x' % b for b in row),
                ''.join(chr(b) if b is not None and 0x20 <= b < 0x7F else '.' for b in row)))
        return ''.join(out)

    @staticmethod
    def bitaddr(b):
        return ('iram', 0x20 + (b >> 3), b & 7) if b < 0x80 else ('sfr', b & 0xF8, b & 7)

    def command(self, line):
        w = shlex.split(line)
        if not w:
            return ''
        c, a = w[0], w[1:]
        num = lambda i: int(a[i], 0)
        be = self.be
        if c in ('di', 'ds', 'dx', 'dc'):
            return self.rows({'di': 'iram', 'ds': 'sfr', 'dx': 'xram', 'dc': 'rom'}[c], num(0), num(1))
        if c == 'dump':
            if a[0] in self.SPACES:
                return self.rows(a[0], num(1), num(2) if len(a) > 2 else num(1))
            s, addr, n = self.bitaddr(num(0))
            v = be.read(s, addr, 1)[0]
            return '0x%02x %s\n' % (num(0), '?' if v is None else v >> n & 1)
        if c == 'set' and a[0] == 'mem':
            if a[1] not in self.SPACES:
                raise ValueError('memory space')
            be.write(a[1], num(2), [int(x, 0) & 0xFF for x in a[3:]])
            return ''
        if c == 'set' and a[0] == 'bit':
            s, addr, n = self.bitaddr(num(1))
            v = be.read(s, addr, 1)[0]
            if v is None:
                raise BackendError('the byte around the bit is not known')
            be.write(s, addr, [v & ~(1 << n) | (num(2) & 1) << n])
            return ''
        if c == 'pc':
            if a:
                be.set_pc(num(0))
            return 'PC= 0x%06x\n' % be.get_pc()
        if c in ('break', 'tbreak'):
            addr = num(0)
            if addr not in self.user:
                if be.max_breaks is not None and len(self.user) >= be.max_breaks - 1:
                    raise BackendError('no break point left at 0x%06x: the target has %d, one is kept for '
                                       'next / finish' % (addr, be.max_breaks))
                self.user.append(addr)
                if c == 'tbreak':
                    self.tmp.add(addr)
            return 'Breakpoint at 0x%06x\n' % addr
        if c == 'clear':
            if num(0) in self.user:
                self.user.remove(num(0))
                self.tmp.discard(num(0))
            return ''
        if c == 'info':
            return ''.join('0x%06x\n' % x for x in self.user)
        if c == 'file':
            be.load(a[0])
            return ''
        if c in ('reset', 'res'):
            be.reset()
            return ''
        if c == 'step':
            return self.report(be.step(self.irq))
        if c == 'next':
            return self.report(self.next())
        if c == 'run':
            if a:
                be.set_pc(num(0))
            return self.report(self.go())
        if c == 'until':
            return self.report(self.until(num(0), num(1)))
        if c == 'stepi':
            self.irq = bool(num(0))
            return ''
        if c == 'stop':
            return ''
        raise ValueError('unknown command')


def main():
    ap = argparse.ArgumentParser(description='target server of sdcdb -mt51 (127.0.0.1 only)')
    ap.add_argument('-r', '--port', type=int, default=9756)
    ap.add_argument('-P', action='store_true', help=argparse.SUPPRESS)
    ap.add_argument('--once', action='store_true')
    ap.add_argument('--sys', action='store_true')
    ap.add_argument('--backend')
    ap.add_argument('--log', help='write the protocol to this file')
    ap.add_argument('ihx', nargs='?')
    a = ap.parse_args()
    if a.backend:
        sys.path.insert(0, HERE)
        mod, _, arg = a.backend.partition(':')
        be = importlib.import_module(mod).open_backend(arg)
    else:
        be = SimBackend(a.sys)
    if a.ihx:
        be.load(a.ihx)
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(('127.0.0.1', a.port))
        s.listen(1)
        print('pdsim51: %s, 127.0.0.1:%d' % (be.name, s.getsockname()[1]), flush=True)
        log = open(a.log, 'w', buffering=1) if a.log else None
        try:
            while True:
                conn, _ = s.accept()
                with conn:
                    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    Server(be, log).serve(conn)
                if a.once:
                    break
        except KeyboardInterrupt:
            pass
        finally:
            be.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
