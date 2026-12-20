# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026, the powerdrive authors

"""The bus engine: one single AHB transfer at a time.

    rq --> IDLE (latch the request) --> ADDR (NONSEQ, until hready) --> DATA (until hready: done, rd, err) --> IDLE"""
from cyhdl import *

from .xu_defs import *


@block
def xu_bus(
        clk: ClkSignal,
        rst: ResetSignal,
        # the request: taken in a clock with `free`
        rq: Bool,
        qa: Word32,
        qw: Bool,
        qsz: Bit2,
        qd: Word32,
        qstrb: Bit4,
        # the answer, valid with `done`
        done: Bool.Output,
        rd: Word32.Output,
        err: Bool.Output,
        free: Bool.Output,
        m: AhbManager.Output):

    state_t = enum("IDLE", "ADDR", "DATA")
    state = Signal(state_t.IDLE)
    q_a = Word32()
    q_w = Bool()
    q_sz = Bit2()
    q_d = Word32()
    q_strb = Bit4()

    @always_seq(clk.posedge, rst)
    def engine():
        if state == state_t.IDLE:
            if rq:
                q_a.next = qa
                q_w.next = qw
                q_sz.next = qsz
                q_d.next = qd
                q_strb.next = qstrb
                state.next = state_t.ADDR
        elif state == state_t.ADDR:
            if m.hready:
                state.next = state_t.DATA
        else:
            if m.hready:
                state.next = state_t.IDLE

    @always_comb
    def handshake():
        free.next = state == state_t.IDLE
        done.next = (state == state_t.DATA) & m.hready
        if state == state_t.ADDR:
            m.htrans.next = 2                   # NONSEQ
        else:
            m.htrans.next = 0

    _wires_ = [
        m.haddr.wireup(q_a),
        m.hwrite.wireup(q_w),
        m.hsize.wireup(concat(False, q_sz)),
        m.hwdata.wireup(q_d),
        m.hwstrb.wireup(q_strb),
        rd.wireup(m.hrdata),
        err.wireup(m.hresp),
    ]

    return locals()
