# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026, the powerdrive authors

"""The code memory: 32 KB in a block RAM at 0000h-7FFFh, a bank of 32 KB on the bus behind a cache at 8000h-FFFFh.

Every array is read with rom_addr, so the byte, the tag and the valid bit stand beside the address (fa) one clock
later, as the T51 expects of its ROM.  The cache is direct-mapped, 128 lines of 32 bytes.  A miss holds `ready` low and
fills the line with eight word reads:

    IDLE --miss--> FILL (8 words) --> SETTLE (the arrays are read again) --> IDLE"""
from cyhdl import *

from .xu_defs import *
from .xu_ram import ram_async, ram_sync

LINES = 128


@block
def xu_fetch(
        clk: ClkSignal,
        rst: ResetSignal,
        rom_addr: Word16,
        rom_data: Byte.Output,
        ready: Bool.Output,
        fa: Word16.Output,              # the address rom_data belongs to
        cbank: Word16,
        cbase: Word32,
        inval: Bool,                    # empties the cache
        # the loader's write port to the block RAM
        cl_we: Bool,
        cl_a: Signal.Type(intbv()[15:]),
        cl_d: Byte,
        # line fills
        rq: Bool.Output,
        rqa: Word32.Output,
        done: Bool,
        rd: Word32,
        INITDATA=None):

    state_t = enum("IDLE", "FILL", "SETTLE")
    state = Signal(state_t.IDLE)

    common_a = Signal(intbv()[15:])
    common_q = Byte()
    word_ra = Signal(intbv()[10:])
    word_wa = Signal(intbv()[10:])
    word_q = Word32()
    word_we = Bool()
    line = Signal(intbv()[7:])          # the line rom_addr lies in
    tag_mem_q = Signal(intbv()[19:])
    tag_we = Bool()

    tag = Signal(intbv()[19:])          # tag and valid bit of fa's line
    hit_valid = Bool()
    valid = Signal(intbv()[LINES:])
    valid_now = Bool()
    want = Signal(intbv()[19:])
    miss = Bool()
    cached = Byte()

    k = Bit3()                          # the line being filled: word, address, number, tag
    fill_base = Word32()
    fill_line = Signal(intbv()[7:])
    fill_tag = Signal(intbv()[19:])

    common = ram_sync(clk=clk, raddr=common_a, rdata=common_q, we=cl_we, waddr=cl_a, wdata=cl_d, INITDATA=INITDATA)
    words = ram_sync(clk=clk, raddr=word_ra, rdata=word_q, we=word_we, waddr=word_wa, wdata=rd)
    tags = ram_async(clk=clk, raddr=line, rdata=tag_mem_q, we=tag_we, waddr=fill_line, wdata=fill_tag)

    @always_comb
    def valid_bit():
        valid_now.next = False
        for i in range(LINES):
            if line == i:
                valid_now.next = valid[i]

    @always_seq(clk.posedge, rst)
    def lookup():
        fa.next = rom_addr
        tag.next = tag_mem_q
        hit_valid.next = valid_now

    @always_comb
    def check():
        want.next = concat(cbank, fa[15:12])
        miss.next = fa[15] & ~(hit_valid & (tag == want))

    @always_comb
    def byte_select():
        if fa[2:0] == 0:
            cached.next = word_q[8:0]
        elif fa[2:0] == 1:
            cached.next = word_q[16:8]
        elif fa[2:0] == 2:
            cached.next = word_q[24:16]
        else:
            cached.next = word_q[32:24]

    @always_comb
    def data_select():
        if fa[15]:
            rom_data.next = cached
        else:
            rom_data.next = common_q

    @always_seq(clk.posedge, rst)
    def fill():
        if state == state_t.IDLE:
            if miss:
                fill_base.next = cbase + concat(False, cbank, fa[15:5], intbv(0)[5:])
                fill_line.next = fa[12:5]
                fill_tag.next = want
                k.next = 0
                state.next = state_t.FILL
        elif state == state_t.FILL:
            if done:
                k.next = k + 1
                if k == 7:
                    for i in range(LINES):
                        if fill_line == i:
                            valid[i].next = True
                    state.next = state_t.SETTLE
        else:
            state.next = state_t.IDLE
        if inval:
            valid.next = 0

    @always_comb
    def handshake():
        ready.next = (state == state_t.IDLE) & ~miss
        rq.next = state == state_t.FILL
        word_we.next = (state == state_t.FILL) & done
        tag_we.next = (state == state_t.FILL) & done & (k == 7)

    _wires_ = [
        common_a.wireup(rom_addr[15:0]),
        word_ra.wireup(rom_addr[12:2]),
        line.wireup(rom_addr[12:5]),
        word_wa.wireup(concat(fill_line, k)),
        rqa.wireup(concat(fill_base[32:5], k, intbv(0)[2:])),
    ]

    return locals()
