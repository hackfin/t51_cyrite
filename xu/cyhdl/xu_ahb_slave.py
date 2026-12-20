# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026, the powerdrive authors

"""An AHB-Lite subordinate port as single accesses.

A write is offered (wr_valid) in its data phase and taken with wr_ready; werr with it refuses it.  A read's address is
offered (rd_valid) in its address phase already, and again until rd_ready takes it; the answer comes with ans_valid, at
the earliest in the next clock.  A refused transfer gets the two-cycle ERROR response.

    IDLE --take--> DATA --take--> DATA ...      DATA --refused--> ERR2 --> IDLE or DATA"""
from cyhdl import *

from .xu_defs import *


@block
def xu_ahb_slave(
        clk: ClkSignal,
        rst: ResetSignal,
        a: AhbSubordinate.Output,
        # both addresses: of the word, the two low bits 0
        wr_addr: Word32.Output,
        wr_data: Word32.Output,
        wr_strb: Bit4.Output,
        wr_valid: Bool.Output,
        wr_ready: Bool,
        werr: Bool,
        rd_addr: Word32.Output,
        rd_valid: Bool.Output,
        rd_ready: Bool,
        ans_data: Word32,
        ans_err: Bool,
        ans_valid: Bool,
        ans_ready: Bool.Output):

    state_t = enum("IDLE", "DATA", "ERR2")
    state = Signal(state_t.IDLE)
    addr = Word32()                     # the transfer in its data phase
    write = Bool()
    size = Bit3()
    owed = Bool()                       # its read address was not taken yet
    take = Bool()                       # an address phase is accepted in this clock
    done = Bool()                       # the data phase ends in this clock
    bad = Bool()                        # ... refused
    lanes = Bit4()                      # the bytes the transfer covers

    @always_comb
    def accept():
        take.next = a.hsel & a.hready & a.htrans[1]

    @always_seq(clk.posedge, rst)
    def address_phase():
        if take:
            addr.next = a.haddr
            write.next = a.hwrite
            size.next = a.hsize
            owed.next = ~a.hwrite & ~rd_ready
        if owed & rd_ready:
            owed.next = False

    @always_comb
    def read_request():
        rd_valid.next = (take & ~a.hwrite) | owed
        if owed:
            rd_addr.next = concat(addr[32:2], intbv(0)[2:])
        else:
            rd_addr.next = concat(a.haddr[32:2], intbv(0)[2:])

    @always_comb
    def byte_lanes():
        for i in range(4):
            lanes[i].next = (size >= 2) | ((size == 1) & (addr[1] == bool(i >> 1))) | ((size == 0) & (addr[2:0] == i))

    @always_comb
    def data_phase():
        done.next = False
        bad.next = False
        if state == state_t.DATA:
            if write:
                done.next = wr_ready
                bad.next = wr_ready & werr
            else:
                done.next = ans_valid
                bad.next = ans_valid & ans_err

    @always_comb
    def handshake():
        wr_valid.next = (state == state_t.DATA) & write
        ans_ready.next = (state == state_t.DATA) & ~write

    @always_comb
    def response():
        if state == state_t.DATA:
            a.hreadyout.next = done & ~bad      # an ERROR's first cycle holds the bus
            a.hresp.next = bad
        else:
            a.hreadyout.next = True
            a.hresp.next = state == state_t.ERR2

    @always_seq(clk.posedge, rst)
    def control():
        if state == state_t.DATA:
            if bad:
                state.next = state_t.ERR2
            elif done & ~take:
                state.next = state_t.IDLE
        elif take:
            state.next = state_t.DATA
        else:
            state.next = state_t.IDLE

    _wires_ = [
        wr_addr.wireup(concat(addr[32:2], intbv(0)[2:])),
        wr_data.wireup(a.hwdata),
        wr_strb.wireup(a.hwstrb & lanes),
        a.hrdata.wireup(ans_data),
    ]

    return locals()
