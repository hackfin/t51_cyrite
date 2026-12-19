#!/usr/bin/env python3
"""t51sim_seg.py -- instruction-set simulator for sdcc -mt51 test programs.

T51 core (8051 ISA, SecondDPTR = 1) plus the XU segment registers of
spec/abi.md T13.2 / T13.9 (8086-style: address = seg16 * 4096 + off16):

  MOVX @DPTR, DPS.0 = 0  ->  DSEG  (B1h/B2h) * 4096 + DPH:DPL
  MOVX @DPTR, DPS.0 = 1  ->  DSEG1 (B3h/B4h) * 4096 + DPH1:DPL1
  MOVX @Ri               ->  SSEG  (B5h/B6h) * 4096 + P2:Ri
  code 8000h-FFFFh       ->  bank CBL (A1h): image address CBL * 10000h + a

Data memory is one linear byte space (linear addresses below 10000h are the old
64 KB xdata map). T51 deviations modelled: DPS is one bit (no toggle, no
auto-increment); JMP @A+DPTR sign-extends A (isa.md 9.2); MOV Rn,dir and
MOV @Ri,dir directly behind INC DPTR read the bytes of the data pointer that
DPS does not select as 00h; DIV AB (84h) and the
reserved A5h are reported as errors (sdcc -mt51 must never emit them).

Clocks: T51 clocks per opcode (spec/opcodes.tsv, no wait states), conditional
branches n/t, +1 for MOVX directly after MOVX (movx_Stall).

Simulation-only SFRs (not in the XU):
  99h SBUF   write: character to stdout
  FEh EXIT   write: stop, exit code = value
  F9h MARK   write: record (value, clocks) -- for hot-path measurements
  FAh TACK   write: clear the timer interrupt request
  FBh TPERL, FCh TPERH  write: timer interrupt period in clocks (0 = off);
             raises interrupt line 1 (vector 000Bh) when IE.7 and IE.1 are set

usage: t51sim_seg.py prog.ihx [--max N] [--trace] [--marks]
"""
import sys

CLK = """
00:1 01:3 02:3 03:1 04:1 05:2 06:1 07:1 08:1 09:1 0A:1 0B:1 0C:1 0D:1 0E:1 0F:1
10:3/4 11:3 12:3 13:1 14:1 15:2 16:1 17:1 18:1 19:1 1A:1 1B:1 1C:1 1D:1 1E:1 1F:1
20:3/4 21:3 22:3 23:1 24:2 25:2 26:1 27:1 28:1 29:1 2A:1 2B:1 2C:1 2D:1 2E:1 2F:1
30:3/4 31:3 32:3 33:1 34:2 35:2 36:1 37:1 38:1 39:1 3A:1 3B:1 3C:1 3D:1 3E:1 3F:1
40:2/3 41:3 42:2 43:3 44:2 45:2 46:1 47:1 48:1 49:1 4A:1 4B:1 4C:1 4D:1 4E:1 4F:1
50:2/3 51:3 52:2 53:3 54:2 55:2 56:1 57:1 58:1 59:1 5A:1 5B:1 5C:1 5D:1 5E:1 5F:1
60:2/3 61:3 62:2 63:3 64:2 65:2 66:1 67:1 68:1 69:1 6A:1 6B:1 6C:1 6D:1 6E:1 6F:1
70:2/3 71:3 72:2 73:2 74:2 75:3 76:2 77:2 78:2 79:2 7A:2 7B:2 7C:2 7D:2 7E:2 7F:2
80:3 81:3 82:2 83:4 84:12 85:3 86:2 87:2 88:2 89:2 8A:2 8B:2 8C:2 8D:2 8E:2 8F:2
90:3 91:3 92:2 93:4 94:2 95:2 96:1 97:1 98:1 99:1 9A:1 9B:1 9C:1 9D:1 9E:1 9F:1
A0:2 A1:3 A2:2 A3:1 A4:1 A5:1 A6:3 A7:3 A8:3 A9:3 AA:3 AB:3 AC:3 AD:3 AE:3 AF:3
B0:2 B1:3 B2:2 B3:1 B4:3/4 B5:3/4 B6:3/4 B7:3/4 B8:3/4 B9:3/4 BA:3/4 BB:3/4 BC:3/4 BD:3/4 BE:3/4 BF:3/4
C0:3 C1:3 C2:2 C3:1 C4:1 C5:2 C6:1 C7:1 C8:1 C9:1 CA:1 CB:1 CC:1 CD:1 CE:1 CF:1
D0:3 D1:3 D2:2 D3:1 D4:1 D5:3/4 D6:1 D7:1 D8:2/3 D9:2/3 DA:2/3 DB:2/3 DC:2/3 DD:2/3 DE:2/3 DF:2/3
E0:2 E1:3 E2:2 E3:2 E4:1 E5:2 E6:1 E7:1 E8:1 E9:1 EA:1 EB:1 EC:1 ED:1 EE:1 EF:1
F0:1 F1:3 F2:1 F3:1 F4:1 F5:2 F6:1 F7:1 F8:1 F9:1 FA:1 FB:1 FC:1 FD:1 FE:1 FF:1
"""
CN = [0] * 256
CT = [0] * 256
for tok in CLK.split():
    h, c = tok.split(':')
    n, _, t = c.partition('/')
    CN[int(h, 16)] = int(n)
    CT[int(h, 16)] = int(t or n)
# RET/RETI = 3 clocks (isa.md 7.3); the table above has them
ACC, B, PSW, SP, DPL, DPH, DPL1, DPH1, DPS, P2, IE = 0xE0, 0xF0, 0xD0, 0x81, 0x82, 0x83, 0x84, 0x85, 0x86, 0xA0, 0xA8
CBL, DSEGL, DSEGH, DSEG1L, DSEG1H, SSEGL, SSEGH = 0xA1, 0xB1, 0xB2, 0xB3, 0xB4, 0xB5, 0xB6


class SimError(Exception):
    pass


class T51:
    def __init__(self, image):
        self.code = image
        self.iram = bytearray(256)
        self.sfr = bytearray(256)
        self.xmem = {}
        self.pc = 0
        self.clk = 0
        self.ninsn = 0
        self.sfr[SP] = 7
        self.out = []
        self.exit = None
        self.marks = []
        self.tper = 0
        self.tnext = 0
        self.tpend = False
        self.in_isr = False
        self.prev_movx = False
        self.prev_inc = False       # the last instruction was INC DPTR
        self.trace = False
        self.nirq = 0
        self.max_sp = 7

    # ---------------- memories
    def xrd(self, a):
        p = self.xmem.get(a >> 12)
        return p[a & 0xFFF] if p else 0

    def xwr(self, a, v):
        p = self.xmem.get(a >> 12)
        if p is None:
            p = self.xmem[a >> 12] = bytearray(4096)
        p[a & 0xFFF] = v & 0xFF

    def crd(self, a):
        a &= 0xFFFF
        if a >= 0x8000:
            a += self.sfr[CBL] << 16
        return self.code[a] if a < len(self.code) else 0xFF

    def seg(self, lo):
        return self.sfr[lo] | (self.sfr[lo + 1] << 8)

    def dptr_regs(self):
        return (DPL1, DPH1) if self.sfr[DPS] & 1 else (DPL, DPH)

    def dptr(self):
        l, h = self.dptr_regs()
        return self.sfr[l] | (self.sfr[h] << 8)

    def set_dptr(self, v):
        l, h = self.dptr_regs()
        self.sfr[l] = v & 0xFF
        self.sfr[h] = (v >> 8) & 0xFF

    def movx_addr_dptr(self):
        s = self.seg(DSEG1L) if self.sfr[DPS] & 1 else self.seg(DSEGL)
        return (s * 4096 + self.dptr()) & 0xFFFFFFFF

    def movx_addr_ri(self, i):
        return (self.seg(SSEGL) * 4096 + ((self.sfr[P2] << 8) | self.reg(i))) & 0xFFFFFFFF

    def rd_dir(self, a):
        if a < 0x80:
            return self.iram[a]
        if a == ACC:
            return self.sfr[ACC]
        return self.sfr[a]

    def wr_dir(self, a, v):
        v &= 0xFF
        if a < 0x80:
            self.iram[a] = v
            return
        if a == 0x99:
            self.out.append(chr(v))
            sys.stdout.write(chr(v))
            sys.stdout.flush()
            return
        if a == 0xFE:
            self.exit = v
            return
        if a == 0xF9:
            self.marks.append((v, self.clk, self.ninsn))
            return
        if a == 0xFA:
            self.tpend = False
            return
        if a == 0xFB or a == 0xFC:
            self.sfr[a] = v
            self.tper = self.sfr[0xFB] | (self.sfr[0xFC] << 8)
            self.tnext = self.clk + self.tper
            return
        if a == DPS:
            v &= 1          # one bit only (SecondDPTR = 1)
        self.sfr[a] = v
        if a == PSW or a == ACC:
            self.fix_parity()

    def rd_ind(self, a):
        return self.iram[a]

    def wr_ind(self, a, v):
        self.iram[a] = v & 0xFF

    def bank(self):
        return self.sfr[PSW] & 0x18

    def reg(self, n):
        return self.iram[self.bank() + n]

    def setreg(self, n, v):
        self.iram[self.bank() + n] = v & 0xFF

    # bits
    def bit_addr(self, b):
        if b < 0x80:
            return 0x20 + (b >> 3), b & 7
        return b & 0xF8, b & 7

    def rd_bit(self, b):
        a, n = self.bit_addr(b)
        return (self.rd_dir(a) >> n) & 1

    def wr_bit(self, b, v):
        a, n = self.bit_addr(b)
        x = self.rd_dir(a)
        x = (x | (1 << n)) if v else (x & ~(1 << n))
        self.wr_dir(a, x)

    # flags
    @property
    def cy(self):
        return self.sfr[PSW] >> 7

    def set_cy(self, c):
        self.sfr[PSW] = (self.sfr[PSW] & 0x7F) | (0x80 if c else 0)

    def fix_parity(self):
        p = bin(self.sfr[ACC]).count('1') & 1
        self.sfr[PSW] = (self.sfr[PSW] & 0xFE) | p

    @property
    def a(self):
        return self.sfr[ACC]

    def set_a(self, v):
        self.sfr[ACC] = v & 0xFF
        self.fix_parity()

    def push(self, v):
        sp = (self.sfr[SP] + 1) & 0xFF
        self.sfr[SP] = sp
        self.iram[sp] = v & 0xFF
        if sp > self.max_sp:
            self.max_sp = sp

    def pop(self):
        sp = self.sfr[SP]
        v = self.iram[sp]
        self.sfr[SP] = (sp - 1) & 0xFF
        return v

    def add(self, v, c=0):
        a = self.a
        r = a + v + c
        cy = r > 0xFF
        ac = ((a & 0xF) + (v & 0xF) + c) > 0xF
        ov = ((a ^ r) & (v ^ r) & 0x80) != 0
        self.set_a(r)
        psw = self.sfr[PSW] & ~(0x80 | 0x40 | 0x04)
        psw |= (0x80 if cy else 0) | (0x40 if ac else 0) | (0x04 if ov else 0)
        self.sfr[PSW] = psw
        self.fix_parity()

    def subb(self, v):
        a = self.a
        c = self.cy
        r = a - v - c
        cy = r < 0
        ac = ((a & 0xF) - (v & 0xF) - c) < 0
        r &= 0xFF
        ov = ((a ^ v) & (a ^ r) & 0x80) != 0
        self.set_a(r)
        psw = self.sfr[PSW] & ~(0x80 | 0x40 | 0x04)
        psw |= (0x80 if cy else 0) | (0x40 if ac else 0) | (0x04 if ov else 0)
        self.sfr[PSW] = psw
        self.fix_parity()

    # ---------------- interrupts
    def check_irq(self):
        if self.tper and self.clk >= self.tnext:
            self.tpend = True
            self.tnext = self.clk + self.tper
        ie = self.sfr[IE]
        if self.tpend and not self.in_isr and (ie & 0x80) and (ie & 0x02):
            self.in_isr = True
            self.nirq += 1
            self.push(self.pc & 0xFF)
            self.push(self.pc >> 8)
            self.pc = 0x000B
            self.clk += 3

    # ---------------- execute
    def step(self):
        pc = self.pc
        op = self.crd(pc)
        f = lambda i: self.crd(pc + i)
        taken = False
        n = 1
        movx = False
        lo = op & 0x0F
        hi = op >> 4

        def rel(off):
            return (pc + n + (off - 256 if off & 0x80 else off)) & 0xFFFF

        # operand helpers for the regular 8051 columns 4..F
        def src(col):  # value of column operand (col 5..F)
            if col == 5:
                return self.rd_dir(f(1))
            if col in (6, 7):
                return self.rd_ind(self.reg(col - 6))
            return self.reg(col - 8)

        if lo >= 4 and hi in (0x0, 0x1) and op not in (0x04, 0x14):  # INC/DEC dir,@Ri,Rn
            d = 1 if hi == 0 else -1
            if lo == 5:
                a = f(1); n = 2
                self.wr_dir(a, self.rd_dir(a) + d)
            elif lo in (6, 7):
                r = self.reg(lo - 6); self.wr_ind(r, self.rd_ind(r) + d)
            else:
                self.setreg(lo - 8, self.reg(lo - 8) + d)
        elif op == 0x04:
            self.set_a(self.a + 1)
        elif op == 0x14:
            self.set_a(self.a - 1)
        elif lo >= 4 and hi in (2, 3, 4, 5, 6, 9) and not (lo == 4 and hi in (4, 5, 6)) or op in (0x44, 0x54, 0x64, 0x94, 0x24, 0x34):
            # ADD, ADDC, ORL, ANL, XRL, SUBB  A,<src>
            if lo == 4:
                v = f(1); n = 2
            elif lo == 5:
                v = self.rd_dir(f(1)); n = 2
            else:
                v = src(lo)
            if hi == 2:
                self.add(v)
            elif hi == 3:
                self.add(v, self.cy)
            elif hi == 4:
                self.set_a(self.a | v)
            elif hi == 5:
                self.set_a(self.a & v)
            elif hi == 6:
                self.set_a(self.a ^ v)
            else:
                self.subb(v)
        elif lo >= 6 and hi == 7:  # MOV @Ri/Rn,#imm
            v = f(1); n = 2
            if lo < 8:
                self.wr_ind(self.reg(lo - 6), v)
            else:
                self.setreg(lo - 8, v)
        elif lo >= 6 and hi == 8:  # MOV dir,@Ri/Rn
            a = f(1); n = 2
            self.wr_dir(a, self.rd_ind(self.reg(lo - 6)) if lo < 8 else self.reg(lo - 8))
        elif lo >= 6 and hi == 0xA:  # MOV @Ri/Rn,dir
            v = self.rd_dir(f(1)); n = 2
            if self.prev_inc and f(1) in ((DPL, DPH) if self.sfr[DPS] & 1 else (DPL1, DPH1)):
                v = 0               # MOV Rn,dir / MOV @Ri,dir directly behind INC DPTR read the data pointer that DPS does not select as 00h
            if lo < 8:
                self.wr_ind(self.reg(lo - 6), v)
            else:
                self.setreg(lo - 8, v)
        elif lo >= 4 and hi == 0xB and op != 0xB4 and op != 0xB5 or op in (0xB4, 0xB5):  # CJNE
            n = 3
            if op == 0xB4:
                x, y = self.a, f(1)
            elif op == 0xB5:
                x, y = self.a, self.rd_dir(f(1))
            elif lo < 8:
                x, y = self.rd_ind(self.reg(lo - 6)), f(1)
            else:
                x, y = self.reg(lo - 8), f(1)
            self.set_cy(x < y)
            if x != y:
                taken = True
                self.pc = rel(f(2))
        elif lo >= 6 and hi == 0xC:  # XCH A,@Ri/Rn
            if lo < 8:
                r = self.reg(lo - 6); t = self.rd_ind(r); self.wr_ind(r, self.a); self.set_a(t)
            else:
                t = self.reg(lo - 8); self.setreg(lo - 8, self.a); self.set_a(t)
        elif op == 0xC5:
            a = f(1); n = 2; t = self.rd_dir(a); self.wr_dir(a, self.a); self.set_a(t)
        elif op in (0xD6, 0xD7):  # XCHD
            r = self.reg(op - 0xD6); t = self.rd_ind(r)
            self.wr_ind(r, (t & 0xF0) | (self.a & 0x0F)); self.set_a((self.a & 0xF0) | (t & 0x0F))
        elif lo >= 8 and hi == 0xD:  # DJNZ Rn
            n = 2
            v = (self.reg(lo - 8) - 1) & 0xFF
            self.setreg(lo - 8, v)
            if v:
                taken = True; self.pc = rel(f(1))
        elif op == 0xD5:
            n = 3
            a = f(1); v = (self.rd_dir(a) - 1) & 0xFF; self.wr_dir(a, v)
            if v:
                taken = True; self.pc = rel(f(2))
        elif lo >= 6 and hi == 0xE:  # MOV A,@Ri/Rn
            self.set_a(self.rd_ind(self.reg(lo - 6)) if lo < 8 else self.reg(lo - 8))
        elif lo >= 6 and hi == 0xF:  # MOV @Ri/Rn,A
            if lo < 8:
                self.wr_ind(self.reg(lo - 6), self.a)
            else:
                self.setreg(lo - 8, self.a)
        elif lo == 1:  # AJMP / ACALL
            n = 2
            t = ((pc + 2) & 0xF800) | ((op >> 5) << 8) | f(1)
            if op & 0x10:
                r = pc + 2
                self.push(r & 0xFF); self.push(r >> 8)
            taken = True
            self.pc = t
        else:
            n = self.misc(op, pc, f)
            if n is None:
                return
            if isinstance(n, tuple):
                n, taken, movx = n
        if not taken:
            self.pc = (pc + n) & 0xFFFF
        c = CT[op] if taken else CN[op]
        if movx and self.prev_movx:
            c += 1
        self.prev_movx = movx
        self.prev_inc = op == 0xA3
        self.clk += c
        self.ninsn += 1

    def misc(self, op, pc, f):
        """remaining opcodes; returns length, or (length, taken, movx)"""
        def rel(off, n):
            return (pc + n + (off - 256 if off & 0x80 else off)) & 0xFFFF

        if op == 0x00:
            return 1
        if op == 0x02:
            self.pc = (f(1) << 8) | f(2)
            return (3, True, False)
        if op == 0x12:
            r = pc + 3
            self.push(r & 0xFF); self.push(r >> 8)
            self.pc = (f(1) << 8) | f(2)
            return (3, True, False)
        if op in (0x22, 0x32):
            h = self.pop(); l = self.pop()
            self.pc = (h << 8) | l
            if op == 0x32:
                self.in_isr = False
            return (1, True, False)
        if op == 0x80:
            self.pc = rel(f(1), 2)
            return (2, True, False)
        if op in (0x40, 0x50, 0x60, 0x70):
            c = {0x40: self.cy == 1, 0x50: self.cy == 0, 0x60: self.a == 0, 0x70: self.a != 0}[op]
            if c:
                self.pc = rel(f(1), 2)
                return (2, True, False)
            return 2
        if op in (0x10, 0x20, 0x30):  # JBC, JB, JNB
            b = f(1)
            v = self.rd_bit(b)
            c = v == 1 if op != 0x30 else v == 0
            if c:
                if op == 0x10:
                    self.wr_bit(b, 0)
                self.pc = rel(f(2), 3)
                return (3, True, False)
            return 3
        if op == 0x73:  # JMP @A+DPTR, A sign-extended (T51)
            a = self.a
            if a & 0x80:
                a -= 256
            self.pc = (self.dptr() + a) & 0xFFFF
            return (1, True, False)
        if op == 0x03:
            a = self.a; self.set_a((a >> 1) | ((a & 1) << 7)); return 1
        if op == 0x13:
            a = self.a; c = self.cy; self.set_cy(a & 1); self.set_a((a >> 1) | (c << 7)); return 1
        if op == 0x23:
            a = self.a; self.set_a(((a << 1) | (a >> 7)) & 0xFF); return 1
        if op == 0x33:
            a = self.a; c = self.cy; self.set_cy(a >> 7); self.set_a(((a << 1) | c) & 0xFF); return 1
        if op in (0x42, 0x52, 0x62):  # ORL/ANL/XRL dir,A
            a = f(1); v = self.rd_dir(a)
            v = {0x42: v | self.a, 0x52: v & self.a, 0x62: v ^ self.a}[op]
            self.wr_dir(a, v); return 2
        if op in (0x43, 0x53, 0x63):  # dir,#imm
            a = f(1); v = self.rd_dir(a); i = f(2)
            v = {0x43: v | i, 0x53: v & i, 0x63: v ^ i}[op]
            self.wr_dir(a, v); return 3
        if op == 0x72:
            self.set_cy(self.cy | self.rd_bit(f(1))); return 2
        if op == 0xA0:
            self.set_cy(self.cy | (1 - self.rd_bit(f(1)))); return 2
        if op == 0x82:
            self.set_cy(self.cy & self.rd_bit(f(1))); return 2
        if op == 0xB0:
            self.set_cy(self.cy & (1 - self.rd_bit(f(1)))); return 2
        if op == 0x74:
            self.set_a(f(1)); return 2
        if op == 0x75:
            self.wr_dir(f(1), f(2)); return 3
        if op == 0x83:  # MOVC A,@A+PC
            self.set_a(self.crd(pc + 1 + self.a)); return 1
        if op == 0x93:  # MOVC A,@A+DPTR (unsigned A)
            self.set_a(self.crd(self.dptr() + self.a)); return 1
        if op == 0x84:
            raise SimError("DIV AB executed at %04X (never allowed in -mt51 code)" % pc)
        if op == 0xA4:  # MUL AB
            r = self.a * self.sfr[B]
            self.set_a(r & 0xFF); self.sfr[B] = r >> 8
            self.set_cy(0)
            self.sfr[PSW] = (self.sfr[PSW] & ~0x04) | (0x04 if r > 0xFF else 0)
            return 1
        if op == 0xA5:
            raise SimError("reserved opcode A5h at %04X" % pc)
        if op == 0x85:  # MOV dir,dir  (src first)
            self.wr_dir(f(2), self.rd_dir(f(1))); return 3
        if op == 0x90:
            self.set_dptr((f(1) << 8) | f(2)); return 3
        if op == 0x92:
            self.wr_bit(f(1), self.cy); return 2
        if op == 0xA2:
            self.set_cy(self.rd_bit(f(1))); return 2
        if op == 0xA3:
            self.set_dptr(self.dptr() + 1); return 1
        if op == 0xB2:
            b = f(1); self.wr_bit(b, 1 - self.rd_bit(b)); return 2
        if op == 0xB3:
            self.set_cy(1 - self.cy); return 1
        if op == 0xC0:
            self.push(self.rd_dir(f(1))); return 2
        if op == 0xD0:
            v = self.pop(); self.wr_dir(f(1), v); return 2
        if op == 0xC2:
            self.wr_bit(f(1), 0); return 2
        if op == 0xC3:
            self.set_cy(0); return 1
        if op == 0xD2:
            self.wr_bit(f(1), 1); return 2
        if op == 0xD3:
            self.set_cy(1); return 1
        if op == 0xC4:
            a = self.a; self.set_a(((a << 4) | (a >> 4)) & 0xFF); return 1
        if op == 0xD4:  # DA A
            a = self.a; c = self.cy
            if (a & 0x0F) > 9 or (self.sfr[PSW] & 0x40):
                a += 6
            if a > 0xFF:
                c = 1
            if ((a >> 4) & 0x1F) > 9 or c:
                a += 0x60
            if a > 0xFF:
                c = 1
            self.set_a(a & 0xFF); self.set_cy(c); return 1
        if op == 0xE4:
            self.set_a(0); return 1
        if op == 0xF4:
            self.set_a(~self.a); return 1
        if op == 0xE5:
            self.set_a(self.rd_dir(f(1))); return 2
        if op == 0xF5:
            self.wr_dir(f(1), self.a); return 2
        if op == 0xE0:
            self.set_a(self.xrd(self.movx_addr_dptr())); return (1, False, True)
        if op in (0xE2, 0xE3):
            self.set_a(self.xrd(self.movx_addr_ri(op - 0xE2))); return (1, False, True)
        if op == 0xF0:
            self.xwr(self.movx_addr_dptr(), self.a); return (1, False, True)
        if op in (0xF2, 0xF3):
            self.xwr(self.movx_addr_ri(op - 0xF2), self.a); return (1, False, True)
        raise SimError("unimplemented opcode %02X at %04X" % (op, pc))

    def run(self, maxclk):
        try:
            while self.exit is None:
                self.check_irq()
                if self.trace:
                    sys.stderr.write("%04X %02X A=%02X SP=%02X DPS=%d\n" % (self.pc, self.crd(self.pc), self.a, self.sfr[SP], self.sfr[DPS]))
                self.step()
                if self.clk > maxclk:
                    raise SimError("timeout after %d clocks, pc=%04X" % (self.clk, self.pc))
        except SimError as e:
            sys.stdout.write("\nSIM ERROR: %s\n" % e)
            return 99
        return self.exit


def load_ihx(fn):
    mem = {}
    base = 0
    for line in open(fn):
        line = line.strip()
        if not line.startswith(':'):
            continue
        d = bytes.fromhex(line[1:])
        cnt, addr, typ = d[0], (d[1] << 8) | d[2], d[3]
        data = d[4:4 + cnt]
        if typ == 0:
            for i, b in enumerate(data):
                mem[base + addr + i] = b
        elif typ == 4:
            base = ((data[0] << 8) | data[1]) << 16
        elif typ == 2:
            base = ((data[0] << 8) | data[1]) << 4
        elif typ == 1:
            break
    top = max(mem) + 1 if mem else 0
    img = bytearray([0xFF]) * max(top, 0x10000)
    for a, b in mem.items():
        img[a] = b
    return img


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    maxclk = 200_000_000
    trace = False
    marks = False
    fn = None
    i = 0
    while i < len(args):
        if args[i] == '--max':
            maxclk = int(args[i + 1]); i += 2; continue
        if args[i] == '--trace':
            trace = True
        elif args[i] == '--marks':
            marks = True
        else:
            fn = args[i]
        i += 1
    s = T51(load_ihx(fn))
    s.trace = trace
    rc = s.run(maxclk)
    if marks:
        for v, c, n in s.marks:
            print("MARK %d clk=%d insn=%d" % (v, c, n))
    print("\n[t51sim_seg] exit=%s clocks=%d insns=%d irqs=%d max_sp=%02X" % (rc, s.clk, s.ninsn, s.nirq, s.max_sp))
    return rc if rc is not None else 98


if __name__ == '__main__':
    sys.exit(main())
