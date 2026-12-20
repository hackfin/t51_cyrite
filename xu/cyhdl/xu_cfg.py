# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026, the powerdrive authors

"""The control port: registers for a loader or debugger, the copy of the CPU's internal RAM, and the way into the
unit's two memories.

    000 ID   004 CTRL   008 STATUS   010 CBASE   014 JTBASE   018 TEXT_BASE   01C TEXT_SIZE   020 EXTIP   024 EXTIE
    028 BPADDR   02C BPCTL   030/034 CYCLE   038 PC   100-1FF internal RAM   8000-FFFF code 0000h-7FFFh, write only
    10000-13FFF the 16 KB data RAM, refused unless the CPU is held

A read is answered in the next clock, one of the data RAM after its four bytes; a word written to a memory is stored a
byte a clock."""
from cyhdl import *

from .xu_ahb_slave import xu_ahb_slave
from .xu_defs import *
from .xu_ram import ram_async


@block
def xu_cfg(
        clk: ClkSignal,
        rst: ResetSignal,
        cs: AhbSubordinate.Output,
        # what it shows
        status: Bit7,
        extip: Bit2,
        pc: Word32,
        iram_wr: Bool,
        iram_addr: Byte,
        iram_wdata: Byte,
        held: Bool,                                     # the CPU is in reset or halted
        # what it sets
        run: Bool.Output,
        haltreq: Bool.Output,
        berrhalt: Bool.Output,
        modereq: Bool.Output,
        cbase: Word32.Output,
        jtbase: Word32.Output,
        text_base: Word32.Output,
        text_size: Word32.Output,
        extie: Bit2.Output,
        bpaddr: Word32.Output,
        bpen: Bool.Output,
        # writes to the code RAM
        cl_we: Bool.Output,
        cl_a: Signal.Type(intbv()[15:]).Output,
        cl_d: Byte.Output,
        # the data RAM's ports, the control port's while lr_en
        lr_en: Bool.Output,
        lr_we: Bool.Output,
        lr_a: Signal.Type(intbv()[14:]).Output,
        lr_d: Byte.Output,
        lr_q: Byte,
        CODE_BASE: int = 0x8F000000,
        RUN_AT_RESET: bool = True):

    wr_addr, wr_data, rd_addr, ans_data = [Word32() for _ in range(4)]
    wr_strb = Bit4()
    wr_valid, wr_ready, werr, rd_valid, rd_ready, ans_err, ans_valid, ans_ready = [Bool() for _ in range(8)]

    # the registers with a reset value of their own; the others reset to 0
    r_run = Signal(bool(RUN_AT_RESET))
    r_cbase = Signal(intbv(CODE_BASE)[32:])
    r_jtbase = Signal(intbv(JTBASE)[32:])
    r_text_base = Signal(intbv(TEXT_BASE)[32:])
    cycle = Signal(intbv()[64:])

    ra = Word16()                                       # the read being answered: its offset
    word = Word32()                                     # ... the word from a memory
    rlocal = Bool()                                     # ... it is the data RAM's:
    rk = Bit3()                                         # ... byte rk addressed, byte rk - 1 arriving; 6: refused
    load_t = enum("IDLE", "LOAD")
    load = Signal(load_t.IDLE)
    la = Signal(intbv()[15:])                           # the word being stored: address, data, strobes, byte
    ld = Word32()
    ls = Bit4()
    k = Bit2()
    wlocal = Bool()                                     # ... it goes to the data RAM
    start = Bool()
    strobe = Bool()
    wlocal_now = Bool()

    port = xu_ahb_slave(clk=clk, rst=rst, a=cs, wr_addr=wr_addr, wr_data=wr_data, wr_strb=wr_strb, wr_valid=wr_valid,
                        wr_ready=wr_ready, werr=werr, rd_addr=rd_addr, rd_valid=rd_valid, rd_ready=rd_ready,
                        ans_data=ans_data, ans_err=ans_err, ans_valid=ans_valid, ans_ready=ans_ready)

    ###### the copy of the internal RAM, a byte lane each ######
    copy_q = [Byte() for _ in range(4)]
    copy_we = [Bool() for _ in range(4)]
    copy_ra = Signal(intbv()[6:])
    copy_wa = Signal(intbv()[6:])
    copy = [ram_async(clk=clk, raddr=copy_ra, rdata=copy_q[i], we=copy_we[i], waddr=copy_wa, wdata=iram_wdata)
            for i in range(4)]

    @always_comb
    def copy_select():
        for i in range(4):
            copy_we[i].next = iram_wr & (iram_addr[2:0] == i)

    ###### reads ######
    @always_seq(clk.posedge, rst)
    def read():
        if rlocal:
            if rk == 1:
                word[8:0].next = lr_q
            if rk == 2:
                word[16:8].next = lr_q
            if rk == 3:
                word[24:16].next = lr_q
            if rk == 4:
                word[32:24].next = lr_q
                ans_valid.next = True
            if rk <= 4:
                rk.next = rk + 1
            if ans_valid & ans_ready:
                ans_valid.next = False
                rlocal.next = False
        elif rd_valid:
            ra.next = rd_addr[16:0]
            if rd_addr[16]:
                rlocal.next = True
                if held:
                    rk.next = 0
                else:
                    rk.next = 6
                    ans_valid.next = True
            else:
                ans_valid.next = True
                word.next = concat(copy_q[3], copy_q[2], copy_q[1], copy_q[0])
        elif ans_ready:
            ans_valid.next = False

    @always_comb
    def read_data():
        if rlocal:
            ans_data.next = word
        elif ra == 0x000:
            ans_data.next = CFG_ID
        elif ra == 0x004:
            ans_data.next = concat(intbv(0)[28:], modereq, berrhalt, haltreq, run)
        elif ra == 0x008:
            ans_data.next = status
        elif ra == 0x010:
            ans_data.next = cbase
        elif ra == 0x014:
            ans_data.next = jtbase
        elif ra == 0x018:
            ans_data.next = text_base
        elif ra == 0x01C:
            ans_data.next = text_size
        elif ra == 0x020:
            ans_data.next = extip
        elif ra == 0x024:
            ans_data.next = extie
        elif ra == 0x028:
            ans_data.next = bpaddr
        elif ra == 0x02C:
            ans_data.next = concat(intbv(0)[31:], bpen)
        elif ra == 0x030:
            ans_data.next = cycle[32:0]
        elif ra == 0x034:
            ans_data.next = cycle[64:32]
        elif ra == 0x038:
            ans_data.next = pc
        elif ra[16:8] == 1:
            ans_data.next = word
        else:
            ans_data.next = 0

    ###### writes: registers at once, a memory word in four clocks ######
    @always_comb
    def write_decode():
        wlocal_now.next = wr_addr[16]
        start.next = (wr_addr[16] & held) | (~wr_addr[16] & wr_addr[15] & ~r_run)
        werr.next = wr_addr[16] & ~held
        if load == load_t.IDLE:
            wr_ready.next = wr_valid & ~start
        else:
            wr_ready.next = k == 3

    @always_seq(clk.posedge, rst)
    def registers():
        if r_run:
            cycle.next = cycle + 1
        if wr_valid & wr_ready & ~wlocal_now & (load == load_t.IDLE):
            if wr_addr[16:0] == 0x004:
                r_run.next = wr_data[0]
                haltreq.next = wr_data[1]
                berrhalt.next = wr_data[2]
                modereq.next = wr_data[3]
            if wr_addr[16:0] == 0x010:
                r_cbase.next = wr_data
            if wr_addr[16:0] == 0x014:
                r_jtbase.next = wr_data
            if wr_addr[16:0] == 0x018:
                r_text_base.next = wr_data
            if wr_addr[16:0] == 0x01C:
                text_size.next = wr_data
            if wr_addr[16:0] == 0x024:
                extie.next = wr_data[2:0]
            if wr_addr[16:0] == 0x028:
                bpaddr.next = wr_data
            if wr_addr[16:0] == 0x02C:
                bpen.next = wr_data[0]

    @always_seq(clk.posedge, rst)
    def loader():
        if load == load_t.IDLE:
            if wr_valid & start:
                la.next = concat(wr_addr[15:2], intbv(0)[2:])
                ld.next = wr_data
                ls.next = wr_strb
                k.next = 0
                wlocal.next = wlocal_now
                load.next = load_t.LOAD
        else:
            k.next = k + 1
            if k == 3:
                load.next = load_t.IDLE

    @always_comb
    def load_byte():
        if k == 0:
            cl_d.next = ld[8:0]
            strobe.next = ls[0]
        elif k == 1:
            cl_d.next = ld[16:8]
            strobe.next = ls[1]
        elif k == 2:
            cl_d.next = ld[24:16]
            strobe.next = ls[2]
        else:
            cl_d.next = ld[32:24]
            strobe.next = ls[3]

    @always_comb
    def memories():
        cl_we.next = (load == load_t.LOAD) & strobe & ~wlocal
        lr_we.next = False
        if (load == load_t.LOAD) & wlocal:
            lr_en.next = True
            lr_we.next = strobe
            lr_a.next = concat(la[14:2], k)
        else:
            lr_en.next = rlocal & (rk <= 3)
            lr_a.next = concat(ra[14:2], rk[2:0])

    _wires_ = [
        run.wireup(r_run),
        cbase.wireup(r_cbase),
        jtbase.wireup(r_jtbase),
        text_base.wireup(r_text_base),
        copy_ra.wireup(rd_addr[8:2]),
        copy_wa.wireup(iram_addr[8:2]),
        rd_ready.wireup(~rlocal),
        ans_err.wireup(rlocal & (rk == 6)),
        cl_a.wireup(concat(la[15:2], k)),
        lr_d.wireup(cl_d),
    ]

    return locals()
