#!/usr/bin/env python3
"""t51sys.py -- system model for the powerdrive t51-mode image: the -mt51 ISS (toolchain/sdcc/test/
t51sim_seg.py, used unchanged through a subclass) plus what that ISS lacks:

  XU data channel   XA0..3 / XOFL,H / XCMD / XD0..3 (toolchain/doc/abi-t51.md), physical 32-bit addresses
  XID, XMODE, XIE   XID = 51h; XIE (A8h) = the 8051 IE layout; interrupt lines (T8):
                    0 EMAC, 1 CLINT MTIP, 4 16550 RX; vector 0003h + 8n; one level (RETI ends it)
  memory            linear data space = DDR offset: DDR (0x8000_0000) and its uncached alias (0xA000_0000)
                    on the data channel are the same bytes as MOVX linear addresses
  CLINT             mtime = T51 clocks (MTIME_HZ = T51_HZ), mtimecmp, msip
  16550             THR -> console callback; RBR / LSR / IER from a host-side input FIFO
  EMAC              the DWC EQoS subset the driver uses (emac.c): SWR, one DMA channel, normal descriptors,
                    TX on tail-pointer writes, RX into owned descriptors; frames to / from a Python peer
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'toolchain', 'sdcc-extension-unit', 'test'))
import t51sim_seg as base                                   # noqa: E402

XID, XIE, XMODE = 0x8F, 0xA8, 0xA9
XA0, XOFL, XOFH, XCMD, XD0 = 0xE1, 0xE5, 0xE6, 0xE7, 0xF1
CLINT, UART, GPIO, EMAC, XUCFG = 0x02000000, 0x10000000, 0x10010000, 0x10030000, 0x10040000


class Emac:
    def __init__(self, sysm):
        self.s = sysm
        self.r = {}
        self.tx_cur = 0
        self.rx_cur = 0
        self.rxq = []                    # frames from the peer
        self.on_tx = None                # callback(frame bytes)
        self.st = 0

    def rd(self, off):
        if off == 0x1000:
            return 0
        if off == 0x1160:
            return self.st
        return self.r.get(off, 0)

    def wr(self, off, v):
        if off == 0x1000 and v & 1:       # SWR
            self.r = {}
            self.tx_cur = self.rx_cur = 0
            self.st = 0
            return
        if off == 0x1160:
            self.st &= ~v
            return
        self.r[off] = v
        if off == 0x1114:
            self.tx_cur = 0
        if off == 0x111C:
            self.rx_cur = 0
        if off == 0x1120:
            self.tx()

    def rd32(self, phys):
        return self.s.phys_rd(phys, 4)

    def wr32(self, phys, v):
        self.s.phys_wr(phys, 4, v)

    def tx(self):
        if not (self.r.get(0x1104, 0) & 1):
            return
        n = self.r.get(0x112C, 0) + 1
        base = self.r.get(0x1114, 0)
        tail = self.r.get(0x1120, 0)
        while True:
            d = base + 16 * self.tx_cur
            if d == tail:
                break
            d3 = self.rd32(d + 12)
            if not d3 & 0x80000000:
                break
            buf, ln = self.rd32(d), self.rd32(d + 8) & 0x3FFF
            frame = bytes(self.s.phys_rd(buf + i, 1) for i in range(ln))
            self.wr32(d + 12, d3 & 0x7FFFFFFF)
            self.tx_cur = (self.tx_cur + 1) % n
            self.st |= 1 | (1 << 15)
            if self.on_tx:
                self.on_tx(frame)

    def poll(self):
        """deliver one queued frame if the RX ring has an owned descriptor"""
        if not self.rxq or not (self.r.get(0x1108, 0) & 1):
            return
        n = self.r.get(0x1130, 0) + 1
        d = self.r.get(0x111C, 0) + 16 * self.rx_cur
        d3 = self.rd32(d + 12)
        if not d3 & 0x80000000:
            self.st |= 1 << 7                 # RBU
            return
        f = self.rxq.pop(0)
        buf = self.rd32(d)
        for i, b in enumerate(f):
            self.s.phys_wr(buf + i, 1, b)
        self.wr32(d + 12, (1 << 29) | (1 << 28) | len(f))
        self.rx_cur = (self.rx_cur + 1) % n
        self.st |= (1 << 6) | (1 << 15)

    def irq(self):
        return (self.st & self.r.get(0x1134, 0) & 0x41) != 0


class Sys(base.T51):
    def __init__(self, image, mtime_div=1):
        super().__init__(image)
        self.cmp = 0xFFFFFFFFFFFFFFFF
        self.msip = 0
        self.uart_in = []
        self.uart_ier = 0
        self.uart_lcr = 0
        self.on_uart = None
        self.emac = Emac(self)
        self.sfr[XID] = 0x51
        self.sfr[XMODE] = 0x40              # MODEREQ as the loader sets it (load.json: t51); MODE 0
        self.mtime_div = mtime_div
        self.bus_err = []

    # ---- physical bus (data channel)
    def phys_rd(self, a, size):
        if 0x80000000 <= a < 0x90000000 or 0xA0000000 <= a < 0xB0000000:
            lin = a & 0x0FFFFFFF
            v = 0
            for i in range(size):
                v |= self.xrd(lin + i) << (8 * i)
            return v
        if CLINT <= a < CLINT + 0x10000:
            o = a - CLINT
            mt = self.clk // self.mtime_div
            if o == 0:
                return self.msip
            if o == 0x4000:
                return self.cmp & 0xFFFFFFFF
            if o == 0x4004:
                return self.cmp >> 32
            if o == 0xBFF8:
                return mt & 0xFFFFFFFF
            if o == 0xBFFC:
                return mt >> 32
            return 0
        if UART <= a < UART + 0x10000:
            r = (a - UART) >> 2
            if r == 0 and not (self.uart_lcr & 0x80):
                return self.uart_in.pop(0) if self.uart_in else 0
            if r == 1:
                return self.uart_ier
            if r == 2:
                return 0xC4 if self.uart_in else 0xC1
            if r == 3:
                return self.uart_lcr
            if r == 5:
                return 0x60 | (1 if self.uart_in else 0)
            return 0
        if EMAC <= a < EMAC + 0x10000:
            return self.emac.rd(a - EMAC)
        if GPIO <= a < GPIO + 0x10000 or XUCFG <= a < XUCFG + 0x10000:
            return 0
        self.bus_err.append(a)
        return 0

    def phys_wr(self, a, size, v):
        if 0x80000000 <= a < 0x90000000 or 0xA0000000 <= a < 0xB0000000:
            lin = a & 0x0FFFFFFF
            for i in range(size):
                self.xwr(lin + i, (v >> (8 * i)) & 0xFF)
            return
        if CLINT <= a < CLINT + 0x10000:
            o = a - CLINT
            if o == 0:
                self.msip = v & 1
            elif o == 0x4000:
                self.cmp = (self.cmp & ~0xFFFFFFFF) | v
            elif o == 0x4004:
                self.cmp = (self.cmp & 0xFFFFFFFF) | (v << 32)
            return
        if UART <= a < UART + 0x10000:
            r = (a - UART) >> 2
            if r == 0 and not (self.uart_lcr & 0x80):
                if self.on_uart:
                    self.on_uart(v & 0xFF)
            elif r == 1 and not (self.uart_lcr & 0x80):
                self.uart_ier = v & 0xFF
            elif r == 3:
                self.uart_lcr = v & 0xFF
            return
        if EMAC <= a < EMAC + 0x10000:
            self.emac.wr(a - EMAC, v)
            return
        if GPIO <= a < GPIO + 0x10000 or XUCFG <= a < XUCFG + 0x10000:
            return
        self.bus_err.append(a)

    def xcmd(self, cmd):
        a = sum(self.sfr[XA0 + i] << (8 * i) for i in range(4))
        if cmd & 0x10:
            off = self.sfr[XOFL] | (self.sfr[XOFH] << 8)
            a = (a + (off - 0x10000 if off & 0x8000 else off)) & 0xFFFFFFFF
        size = 1 << (cmd & 3)
        if cmd & 4:
            v = sum(self.sfr[XD0 + i] << (8 * i) for i in range(size))
            self.phys_wr(a, size, v)
        else:
            v = self.phys_rd(a, size)
            if cmd & 8 and v & (1 << (8 * size - 1)):
                v |= (0xFFFFFFFF << (8 * size)) & 0xFFFFFFFF
            for i in range(4):
                self.sfr[XD0 + i] = (v >> (8 * i)) & 0xFF
        if cmd & 0x20:
            a = (a + size) & 0xFFFFFFFF
            for i in range(4):
                self.sfr[XA0 + i] = (a >> (8 * i)) & 0xFF
        self.clk += 4                       # a data-channel access, FAST bus estimate

    def wr_dir(self, a, v):
        if a == XCMD:
            self.sfr[a] = v & 0xFF
            self.xcmd(v & 0xFF)
            return
        if a == XID:
            return
        if a == XMODE:                      # MODE, LOCK (abi.md section 0)
            if not self.sfr[a] & 0x80:
                self.sfr[a] = (self.sfr[a] & 0x40) | (v & 0x81)
            return
        super().wr_dir(a, v)

    # ---- the data map of xu (not included): linear < 4000h = local RAM, segment 0 above it = W0, W1; the rest = DDR
    def xmap(self, sg, o):
        lin = ((sg << 12) + o) & 0x0FFFFFFF
        if lin < 0x4000:
            return 0x100000000 + lin
        if sg:
            return lin
        w = 0x94 if o & 0x8000 else 0x91
        b = self.sfr[w] | self.sfr[w + 1] << 8 | self.sfr[w + 2] << 16
        if not self.sfr[0x97] >> (o >> 15) & 1:
            return 0x200000000
        return ((b << 15) + (o & 0x7FFF) if o & 0x8000 else (b << 14) + (o & 0x3FFF)) & 0x0FFFFFFF

    def movx_addr_dptr(self):
        return self.xmap(self.seg(base.DSEG1L if self.sfr[base.DPS] & 1 else base.DSEGL), self.dptr())

    def movx_addr_ri(self, i):
        return self.xmap(self.seg(base.SSEGL), self.sfr[base.P2] << 8 | self.reg(i))

    # ---- interrupts: XIE lines 0 (EMAC), 1 (MTIP), 4 (UART)
    def check_irq(self):
        if self.in_isr:
            return
        ie = self.sfr[XIE]
        if not ie & 0x80 or not self.sfr[XMODE] & 1:    # the XU drives int_trig in the t51 mode only
            return
        src = 0
        if self.clk // self.mtime_div >= self.cmp:
            src |= 2
        if self.uart_in and self.uart_ier & 1:
            src |= 0x10
        if self.emac.irq():
            src |= 1
        src &= ie
        if not src:
            return
        n = (src & -src).bit_length() - 1
        self.in_isr = True
        self.nirq += 1
        self.push(self.pc & 0xFF)
        self.push(self.pc >> 8)
        self.pc = 3 + 8 * n
        self.clk += 3

    def run_for(self, clocks):
        """run `clocks` T51 clocks (or until exit); raises base.SimError"""
        end = self.clk + clocks
        step, chk = self.step, self.check_irq
        while self.clk < end and self.exit is None:
            chk()
            step()
        self.emac.poll()


def load(fn):
    return base.load_ihx(fn)


SimError = base.SimError
