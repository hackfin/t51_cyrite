"""t51fast.py -- ctypes front of t51fast.cpp, with the interface of t51sys.Sys that run_test.py uses."""
import ctypes as C, os, subprocess, sys
import t51sys
HERE = os.path.dirname(os.path.abspath(__file__))
ERR = {1: 'bus error at physical address', 2: 'DIV AB executed at', 3: 'reserved opcode at', 4: 'EXIT written'}


def lib(builddir):
    src, so = os.path.join(HERE, 't51fast.cpp'), os.path.join(builddir, 't51fast.so')
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
        tmp = '%s.%d' % (so, os.getpid())
        subprocess.check_call(['g++', '-O2', '-std=c++17', '-Wall', '-shared', '-fPIC', '-o', tmp, src])
        os.replace(tmp, so)
    l = C.CDLL(so)
    P, u64, u32, cp = C.c_void_p, C.c_uint64, C.c_uint32, C.c_char_p
    for n, r, a in (('new', P, [cp, u32, cp, cp]), ('free', None, [P]), ('run', C.c_int, [P, u64]), ('step', None, [P]),
                    ('poll', None, [P]), ('get', u64, [P, C.c_int]), ('regs', None, [P, cp, cp]), ('xrd', C.c_uint8, [P, u32]),
                    ('emac', u32, [P, u32]), ('break', None, [P, u32]), ('timing', None, [P, u32, u32, u32, u32, u32]),
                    ('uart_in', None, [P, C.c_uint8]), ('uart_out', u32, [P, cp, u32]), ('rx', None, [P, cp, u32]),
                    ('tx', C.c_int, [P, cp]), ('prof', None, [P, u32]), ('prof_get', None, [P, P])):
        f = getattr(l, 't51_' + n)
        f.restype, f.argtypes = r, a
    return l


class _Rxq:
    def __init__(self, s): self.s = s
    def append(self, f): self.s.l.t51_rx(self.s.h, bytes(f), len(f))


class _Emac:
    def __init__(self, s): self.rxq, self.on_tx = _Rxq(s), None


class Fast:
    def __init__(self, image, builddir):
        self.l = lib(builddir)
        self.h = self.l.t51_new(bytes(image), len(image), bytes(t51sys.base.CN), bytes(t51sys.base.CT))
        self.emac, self.on_uart = _Emac(self), None
        self.buf = C.create_string_buffer(65536)
    clk = property(lambda s: s.l.t51_get(s.h, 0))
    ninsn = property(lambda s: s.l.t51_get(s.h, 1))
    nirq = property(lambda s: s.l.t51_get(s.h, 2))
    pc = property(lambda s: s.l.t51_get(s.h, 3))
    max_sp = property(lambda s: s.l.t51_get(s.h, 4))

    misses = property(lambda s: s.l.t51_get(s.h, 8))
    miss_clk = property(lambda s: s.l.t51_get(s.h, 9))
    bus = property(lambda s: s.l.t51_get(s.h, 10))
    bus_clk = property(lambda s: s.l.t51_get(s.h, 11))

    def timing(self, rd, wr, line, icache, uart):
        """clocks per DDR read, per DDR write, per I-cache line fill, I-cache on/off, clocks per UART byte (all 0: the
        reference simulator's timing)"""
        self.l.t51_timing(self.h, rd, wr, line, icache, uart)

    def uart_send(self, data):
        for c in data:
            self.l.t51_uart_in(self.h, c)

    def xrd(self, a): return self.l.t51_xrd(self.h, a)

    def regs(self):
        i, s = C.create_string_buffer(256), C.create_string_buffer(256)
        self.l.t51_regs(self.h, i, s)
        return i.raw, s.raw

    def pump(self):
        n = self.l.t51_uart_out(self.h, self.buf, 65536)
        for c in self.buf.raw[:n]:
            self.on_uart and self.on_uart(c)
        while (n := self.l.t51_tx(self.h, self.buf)) >= 0:
            self.emac.on_tx and self.emac.on_tx(self.buf.raw[:n])

    def run_for(self, clocks):
        end = self.clk + clocks
        while (c := self.clk) < end:
            e = self.l.t51_run(self.h, end - c)
            self.pump()
            if e:
                raise t51sys.SimError('%s %X' % (ERR.get(e, '?'), self.l.t51_get(self.h, 5)))

    def run_to(self, addr, clocks):
        """run until the code address (bank << 16 | a) is next; False after `clocks`"""
        self.l.t51_break(self.h, addr)
        end, e = self.clk + clocks, 0
        while (c := self.clk) < end and not e:
            e = self.l.t51_run(self.h, end - c)
            self.pump()
        self.l.t51_break(self.h, 0xFFFFFFFF)
        if e not in (0, 5):
            raise t51sys.SimError('%s %X' % (ERR.get(e, '?'), self.l.t51_get(self.h, 5)))
        return e == 5

    def profile_on(self): self.l.t51_prof(self.h, (256 + 1) << 15)

    def profile(self):
        b = (C.c_uint64 * ((256 + 1) << 15))()
        self.l.t51_prof_get(self.h, b)
        return b
