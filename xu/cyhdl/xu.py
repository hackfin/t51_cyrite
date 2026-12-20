# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026, the powerdrive authors

"""The extension unit (XU): 32-bit addresses beside an unchanged T51.

    rom_*   --> xu_fetch: code RAM, cache       --fill---.
    ram_*   --> segments, 16 KB data RAM        --movx---+--> xu_bus --> m (32-bit bus)
    sfr_*   --> SFR file, data channel (XCMD)   --chan---'
    cfg     --> xu_cfg: registers for a loader or debugger

The CPU waits (cpu_ready low) while a line is filled, a MOVX is on the bus, the data channel works, or a debugger holds
it.  An SFR write belongs to the sfr_addr of the clock before, as in T51_Glue; a read to the sfr_addr of this clock."""
from cyhdl import *

from .xu_bus import xu_bus
from .xu_cfg import xu_cfg
from .xu_defs import *
from .xu_fetch import xu_fetch
from .xu_ram import ram_sync


@block
def xu(
        clk: ClkSignal,
        rst: ResetSignal,                       # synchronous, active high
        # the CPU
        cpu_rst: Bool.Output,                   # its reset, active high
        cpu_ready: Bool.Output,                 # low: it waits
        rom_addr: Word16,
        rom_data: Byte.Output,
        ram_addr: Word16,
        ram_rdata: Byte.Output,
        ram_wdata: Byte,
        ram_rd: Bool,
        ram_wr: Bool,
        movx_ri: Bool,                          # the MOVX in progress is MOVX @Ri
        dptr_sel: Bool,                         # the data pointer in use
        sfr_addr: Bit7,
        sfr_wr: Bool,
        sfr_wdata: Byte,
        sfr_rdata: Byte.Output,
        iram_wr: Bool,                          # a copy of the internal RAM's writes, for a debugger
        iram_addr: Byte,
        iram_wdata: Byte,
        int_trig: Bit7.Output,
        # interrupt sources, levels
        irq0: Bool,
        irq1: Bool,
        irq2: Bool,
        irq4: Bool,
        # memory and devices; the control port; the CPU is stopped by it
        m: AhbManager.Output,
        cfg: AhbSubordinate.Output,
        halted: Bool.Output,
        DDR_BASE: int = 0x80000000,             # where data address 0 lies on the bus
        CODE_BASE: int = 0x8F000000,            # where code bank 0 lies on the bus
        RUN_AT_RESET: bool = True,
        COMMON=None):                           # the 32 KB code RAM's content at power-up, a list of integers

    ###### registers ######
    trst = Signal(bool(1))                      # the CPU and the SFR file are in reset
    sa = Bit7()                                 # the sfr_addr of the clock before
    xw0 = Signal(intbv()[24:])                  # the two data windows
    xw1 = Signal(intbv()[24:])
    xwctl = Signal(intbv()[5:])
    p2 = Signal(intbv(0xFF)[8:])
    cbank = Word16()
    xie = Byte()
    mode = Bool()
    lock = Bool()
    dseg = Word16()
    dseg1 = Word16()
    sseg = Word16()
    mie = Word16()
    mst_mie = Bool()                            # bits 3 and 7 of XMST
    mst_mpie = Bool()
    berr = Bool()
    cmaperr = Bool()
    xa = Word32()
    xof = Word16()
    xd = Word32()

    ###### the control port ######
    run, haltreq, berrhalt, modereq, bpen, held = [Bool() for _ in range(6)]
    cbase, jtbase, text_base, text_size, bpaddr, pc = [Word32() for _ in range(6)]
    extie, extip = [Bit2() for _ in range(2)]
    status = Bit7()
    cl_we, lr_en, lr_we = [Bool() for _ in range(3)]
    cl_a = Signal(intbv()[15:])
    lr_a = Signal(intbv()[14:])
    cl_d, lr_d, local_q = [Byte() for _ in range(3)]

    control = xu_cfg(clk=clk, rst=rst, cs=cfg, status=status, extip=extip, pc=pc, iram_wr=iram_wr, iram_addr=iram_addr,
                     iram_wdata=iram_wdata, held=held, run=run, haltreq=haltreq, berrhalt=berrhalt, modereq=modereq,
                     cbase=cbase, jtbase=jtbase, text_base=text_base, text_size=text_size, extie=extie, bpaddr=bpaddr,
                     bpen=bpen, cl_we=cl_we, cl_a=cl_a, cl_d=cl_d, lr_en=lr_en, lr_we=lr_we, lr_a=lr_a, lr_d=lr_d,
                     lr_q=local_q, CODE_BASE=CODE_BASE, RUN_AT_RESET=RUN_AT_RESET)

    ###### the bus and who uses it: a line fill before the data channel before a MOVX ######
    owner_t = enum("FILL", "CHAN", "MOVX")
    owner = Signal(owner_t.FILL)
    fill_rq, chan_rq, movx_rq = [Bool() for _ in range(3)]
    fill_a, chan_a = [Word32() for _ in range(2)]
    q_rq, q_w, bus_done, bus_err, bus_free = [Bool() for _ in range(5)]
    q_a, q_d, bus_rd = [Word32() for _ in range(3)]
    q_sz = Bit2()
    q_strb = Bit4()
    fill_done, chan_done, movx_done = [Bool() for _ in range(3)]
    csz = Bit2()
    chan_w = Bool()
    chan_d = Word32()
    chan_strb = Bit4()
    phys = Word32()
    movx_strb = Bit4()

    bus = xu_bus(clk=clk, rst=rst, rq=q_rq, qa=q_a, qw=q_w, qsz=q_sz, qd=q_d, qstrb=q_strb, done=bus_done, rd=bus_rd,
                 err=bus_err, free=bus_free, m=m)

    @always_comb
    def arbiter():
        q_rq.next = fill_rq | chan_rq | movx_rq
        if fill_rq:
            q_a.next = fill_a
            q_w.next = False
            q_sz.next = WORD
            q_d.next = 0
            q_strb.next = 15
        elif chan_rq:
            q_a.next = chan_a
            q_w.next = chan_w
            q_sz.next = csz
            q_d.next = chan_d
            q_strb.next = chan_strb
        else:
            q_a.next = phys
            q_w.next = ram_wr
            q_sz.next = BYTE
            q_d.next = concat(ram_wdata, ram_wdata, ram_wdata, ram_wdata)
            q_strb.next = movx_strb

    @always_seq(clk.posedge, rst)
    def bus_owner():
        if bus_free & q_rq:
            if fill_rq:
                owner.next = owner_t.FILL
            elif chan_rq:
                owner.next = owner_t.CHAN
            else:
                owner.next = owner_t.MOVX

    @always_comb
    def answers():
        fill_done.next = bus_done & (owner == owner_t.FILL)
        chan_done.next = bus_done & (owner == owner_t.CHAN)
        movx_done.next = bus_done & (owner == owner_t.MOVX)

    @always_seq(clk.posedge, rst)
    def cpu_reset():
        # it ends only when the bus is quiet, so a transfer it interrupts is answered inside the reset
        trst.next = ~run | (trst & (q_rq | ~bus_free))

    ###### the code memory ######
    wr = Bool()
    inval = Bool()
    fetch_ready = Bool()
    fa = Word16()

    fetch = xu_fetch(clk=clk, rst=rst, rom_addr=rom_addr, rom_data=rom_data, ready=fetch_ready, fa=fa, cbank=cbank,
                     cbase=cbase, inval=inval, cl_we=cl_we, cl_a=cl_a, cl_d=cl_d, rq=fill_rq, rqa=fill_a, done=fill_done,
                     rd=bus_rd, INITDATA=COMMON)

    @always_comb
    def cache_control():
        inval.next = (wr & (sa == XCCTL) & sfr_wdata[0]) | trst

    ###### MOVX: segment x 4096 + offset ######
    space_t = enum("NONE", "LOCAL", "BUS")
    space = Signal(space_t.NONE)
    space_r = Signal(space_t.NONE)              # where ram_rdata comes from
    dseg_now, dseg1_now, sseg_now = [Word16() for _ in range(3)]
    ma = Word16()                               # the access: offset, segment
    mseg = Word16()
    linear = Signal(intbv()[28:])
    movx_q = Byte()                             # the byte a bus read brought
    movx_ok = Bool()                            # the access has been on the bus
    ready = Bool()
    local_ra = Signal(intbv()[14:])
    local_wa = Signal(intbv()[14:])
    local_d = Byte()
    local_we = Bool()
    sum_seg = Word16()

    local_ram = ram_sync(clk=clk, raddr=local_ra, rdata=local_q, we=local_we, waddr=local_wa, wdata=local_d)

    @always_comb
    def segments_now():
        "the segment registers with this clock's write"
        dseg_now.next = dseg
        dseg1_now.next = dseg1
        sseg_now.next = sseg
        if wr:
            if sa == DSEGL:
                dseg_now[8:0].next = sfr_wdata
            if sa == DSEGH:
                dseg_now[16:8].next = sfr_wdata
            if sa == DSEG1L:
                dseg1_now[8:0].next = sfr_wdata
            if sa == DSEG1H:
                dseg1_now[16:8].next = sfr_wdata
            if sa == SSEGL:
                sseg_now[8:0].next = sfr_wdata
            if sa == SSEGH:
                sseg_now[16:8].next = sfr_wdata

    @always_seq(clk.posedge, rst)
    def movx_address():
        if ready:
            ma.next = ram_addr
            if movx_ri:
                mseg.next = sseg_now
            elif dptr_sel:
                mseg.next = dseg1_now
            else:
                mseg.next = dseg_now
        space_r.next = space

    @always_comb
    def movx_map():
        sum_seg.next = mseg + ma[16:12]
        linear.next = concat(sum_seg, ma[12:0])
        phys.next = DDR_BASE + linear
        space.next = space_t.BUS
        if linear[28:14] == 0:
            space.next = space_t.LOCAL
        elif mseg == 0:
            if ma[15]:
                phys.next = concat(xw1[17:0], ma[15:0])
                if ~xwctl[1]:
                    space.next = space_t.NONE
            else:
                phys.next = concat(xw0[18:0], ma[14:0])
                if ~xwctl[0]:
                    space.next = space_t.NONE

    @always_comb
    def movx_request():
        movx_rq.next = (ram_rd | ram_wr) & (space == space_t.BUS) & ~movx_ok
        for i in range(4):
            movx_strb[i].next = phys[2:0] == i

    @always_seq(clk.posedge, rst)
    def movx_answer():
        if ready:
            movx_ok.next = False
        if movx_done:
            movx_ok.next = True
            if phys[2:0] == 0:
                movx_q.next = bus_rd[8:0]
            elif phys[2:0] == 1:
                movx_q.next = bus_rd[16:8]
            elif phys[2:0] == 2:
                movx_q.next = bus_rd[24:16]
            else:
                movx_q.next = bus_rd[32:24]

    @always_comb
    def movx_data():
        if space_r == space_t.BUS:
            ram_rdata.next = movx_q
        elif space_r == space_t.LOCAL:
            ram_rdata.next = local_q
        else:
            ram_rdata.next = 0

    @always_comb
    def local_ports():
        if lr_en:
            local_ra.next = lr_a
            local_wa.next = lr_a
            local_d.next = lr_d
            local_we.next = lr_we
        else:
            local_ra.next = linear[14:0]
            local_wa.next = linear[14:0]
            local_d.next = ram_wdata
            local_we.next = ram_wr & (space == space_t.LOCAL) & ~trst

    ###### the data channel: a write to XCMD starts one transfer between XD and the bus ######
    chan_t = enum("IDLE", "BUS")
    chan = Signal(chan_t.IDLE)
    ccmd = Byte()                               # the command in progress
    go = Bool()
    lookup = Bool()                             # it is a jump table lookup
    clookup = Bool()
    ea = Word32()                               # the address a command written now has
    text_ofs = Word32()
    lookup_ok = Bool()
    misaligned = Bool()
    lane0 = Word32()                            # the answer, shifted to bit 0, then extended
    answer = Word32()

    @always_comb
    def command():
        go.next = wr & (sa == XCMD)
        lookup.next = sfr_wdata[8:6] == CMD_LOOKUP
        if sfr_wdata[CMD_ADDOF]:
            ea.next = xa + xof.signed()
        else:
            ea.next = xa
        text_ofs.next = xa - text_base
        lookup_ok.next = ~xa[1] & (xa >= text_base) & (text_ofs < text_size)
        misaligned.next = ((sfr_wdata[2:0] == HALF) & ea[0]) | ((sfr_wdata[2:0] == WORD) & (ea[2:0] != 0)) | \
            (sfr_wdata[2:0] == 3)

    @always_comb
    def chan_request():
        chan_rq.next = chan == chan_t.BUS
        clookup.next = ccmd[8:6] == CMD_LOOKUP
        chan_w.next = ccmd[CMD_WRITE] & (ccmd[8:6] != CMD_LOOKUP)
        if clookup:
            csz.next = WORD
        else:
            csz.next = ccmd[2:0]
        if csz == BYTE:
            chan_d.next = concat(xd[8:0], xd[8:0], xd[8:0], xd[8:0])
            for i in range(4):
                chan_strb[i].next = chan_a[2:0] == i
        elif csz == HALF:
            chan_d.next = concat(xd[16:0], xd[16:0])
            chan_strb.next = concat(chan_a[1], chan_a[1], ~chan_a[1], ~chan_a[1])
        else:
            chan_d.next = xd
            chan_strb.next = 15

    @always_comb
    def chan_answer():
        if chan_a[2:0] == 0:
            lane0.next = bus_rd
        elif chan_a[2:0] == 1:
            lane0.next = bus_rd[32:8]
        elif chan_a[2:0] == 2:
            lane0.next = bus_rd[32:16]
        else:
            lane0.next = bus_rd[32:24]
        answer.next = lane0
        if csz == HALF:
            answer[32:16].next = 0
            if ccmd[CMD_SEXT] & lane0[15]:
                answer[32:16].next = 0xFFFF
        elif csz != WORD:
            answer[32:8].next = 0
            if ccmd[CMD_SEXT] & lane0[7]:
                answer[32:8].next = 0xFFFFFF

    @always_seq(clk.posedge, rst)
    def channel():
        "the channel and the SFRs it changes: XA, XD and the error bits.  The last assignment counts"
        if movx_done & bus_err:
            berr.next = True
        if chan == chan_t.IDLE:
            if go:
                ccmd.next = sfr_wdata
                if lookup:
                    if lookup_ok:
                        chan_a.next = jtbase + concat(text_ofs[32:2], intbv(0)[2:])
                        chan.next = chan_t.BUS
                    else:
                        xd.next = RT_BADJUMP << 16
                        cmaperr.next = True
                elif misaligned:
                    berr.next = True
                    if ~sfr_wdata[CMD_WRITE]:
                        xd.next = 0
                else:
                    chan_a.next = ea
                    chan.next = chan_t.BUS
        elif chan_done:
            if bus_err:
                berr.next = True
            if ~chan_w:
                if bus_err:
                    xd.next = 0
                else:
                    xd.next = answer
            if ccmd[CMD_INC] & ~clookup:
                if csz == BYTE:
                    xa.next = xa + 1
                elif csz == HALF:
                    xa.next = xa + 2
                else:
                    xa.next = xa + 4
            chan.next = chan_t.IDLE
        if wr:
            if sa == XSTAT:
                if sfr_wdata[1]:
                    berr.next = False
                if sfr_wdata[7]:
                    cmaperr.next = False
            for i in range(4):
                if sa == XA0 + i:
                    xa[8 * i + 8:8 * i].next = sfr_wdata
                if sa == XD0 + i:
                    xd[8 * i + 8:8 * i].next = sfr_wdata
        if trst:
            berr.next = False
            cmaperr.next = False
            xa.next = 0
            xd.next = 0

    ###### interrupts ######
    sources = Bit7()
    mip = Word16()
    irqp = Bool()
    ext = Bool()

    @always_comb
    def interrupts():
        sources.next = concat(False, False, irq4, (berr | cmaperr) & ~berrhalt, irq2, irq1, irq0)
        if mode & xie[7]:
            int_trig.next = xie[7:0] & sources
        else:
            int_trig.next = 0
        ext.next = (extip & extie) != 0
        mip.next = concat(intbv(0)[4:], ext, intbv(0)[3:], irq1, intbv(0)[3:], irq2, intbv(0)[3:])
        irqp.next = ((mip & mie) != 0) & mst_mie

    ###### hold and ready ######
    hold = Bool()
    chan_ready = Bool()

    @always_comb
    def ready_logic():
        hold.next = (haltreq | (bpen & (pc == bpaddr)) | (berrhalt & berr)) & ~trst
        held.next = hold | trst
        chan_ready.next = (chan == chan_t.IDLE) & ~go
        ready.next = fetch_ready & chan_ready & ~movx_rq & ~hold
        status.next = concat(lock, mode, fa == RT_BADJUMP, fa == RT_FATAL, cmaperr, berr, hold)

    ###### the SFR file ######
    # the registers of more than one byte: {SFR address: byte}
    write_bytes = {
        XW0B0: xw0[8:0], XW0B1: xw0[16:8], XW0B2: xw0[24:16],
        XW1B0: xw1[8:0], XW1B1: xw1[16:8], XW1B2: xw1[24:16],
        CBL: cbank[8:0], CBH: cbank[16:8],
        XOFL: xof[8:0], XOFH: xof[16:8],
        XMIEL: mie[8:0], XMIEH: mie[16:8],
    }
    read_bytes = {
        **write_bytes,
        DSEGL: dseg[8:0], DSEGH: dseg[16:8],
        DSEG1L: dseg1[8:0], DSEG1H: dseg1[16:8],
        SSEGL: sseg[8:0], SSEGH: sseg[16:8],
        XMIPL: mip[8:0], XMIPH: mip[16:8],
        XA0: xa[8:0], XA1: xa[16:8], XA2: xa[24:16], XA3: xa[32:24],
        XD0: xd[8:0], XD1: xd[16:8], XD2: xd[24:16], XD3: xd[32:24],
    }

    @always_comb
    def sfr_read():
        if sfr_addr == XID:
            sfr_rdata.next = ID
        elif sfr_addr == XWCTL:
            sfr_rdata.next = xwctl
        elif sfr_addr == P2:
            sfr_rdata.next = p2
        elif sfr_addr == XIE:
            sfr_rdata.next = xie
        elif sfr_addr == XMODE:
            sfr_rdata.next = concat(lock, modereq, intbv(0)[5:], mode)
        elif sfr_addr == XSTAT:
            sfr_rdata.next = concat(cmaperr, intbv(0)[3:], haltreq, irqp, berr, ~chan_ready)
        elif sfr_addr == XMST:
            sfr_rdata.next = concat(mst_mpie, intbv(0)[3:], mst_mie, intbv(0)[3:])
        else:
            sfr_rdata.next = 0
            for a in read_bytes:
                if sfr_addr == a:
                    sfr_rdata.next = read_bytes[a]

    @always_seq(clk.posedge, rst)
    def sfr_write():
        sa.next = sfr_addr
        dseg.next = dseg_now
        dseg1.next = dseg1_now
        sseg.next = sseg_now
        if wr:
            for a in write_bytes:
                if sa == a:
                    write_bytes[a].next = sfr_wdata
            if sa == XWCTL:
                xwctl.next = sfr_wdata[5:0]
            if sa == P2:
                p2.next = sfr_wdata
            if sa == XIE:
                xie.next = sfr_wdata
            if (sa == XMODE) & ~lock:
                mode.next = sfr_wdata[0]
                lock.next = sfr_wdata[7]
            if sa == XMST:
                mst_mie.next = sfr_wdata[3]
                mst_mpie.next = sfr_wdata[7]
        if trst:
            for reg in (xw0, xw1, xwctl, cbank, xie, dseg, dseg1, sseg, mie, xof):
                reg.next = 0
            for bit in (mode, lock, mst_mie, mst_mpie):
                bit.next = False
            p2.next = 0xFF

    _wires_ = [
        wr.wireup(sfr_wr & ~trst),
        extip.wireup(concat(irq0, irq4)),
        pc.wireup(concat(cbank, fa)),
        cpu_rst.wireup(trst),
        cpu_ready.wireup(ready),
        halted.wireup(hold),
    ]

    return locals()
