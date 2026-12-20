# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026, the powerdrive authors

"""The memories: one read and one write port, the read data in a register (block RAM) or not (distributed RAM).

Neither has a reset.  A read in the clock of a write to the same address gives the old content."""
from cyhdl import *
from myirl.library.memory import MemArray

from .xu_defs import *


@block
def ram_sync(
        clk: ClkSignal,
        raddr: Signal,
        rdata: Signal.Output,
        we: Bool,
        waddr: Signal,
        wdata: Signal,
        INITDATA=None):
    "INITDATA: a list of integers, the content at power-up"
    n, width = 2 ** raddr.size(), wdata.size()
    data = INITDATA if INITDATA is not None else [0] * n
    mem = MemArray([intbv(v)[width:] for v in data], init=INITDATA is not None)

    @always(clk.posedge)
    def worker():
        rdata.next = mem[raddr]
        if we:
            mem[waddr].next = wdata

    return locals()


@block
def ram_async(
        clk: ClkSignal,
        raddr: Signal,
        rdata: Signal.Output,
        we: Bool,
        waddr: Signal,
        wdata: Signal):
    n, width = 2 ** raddr.size(), wdata.size()
    mem = MemArray([intbv(0)[width:] for _ in range(n)])

    @always(clk.posedge)
    def worker():
        if we:
            mem[waddr].next = wdata

    _wires_ = [rdata.wireup(mem[raddr])]

    return locals()
