# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026, the powerdrive authors

"""Names and types of the extension unit: the 32-bit bus in both directions, SFR addresses, commands, reset values."""
from cyhdl import *

Bool = Signal.Type(bool)
Bit2 = Signal.Type(intbv()[2:])
Bit3 = Signal.Type(intbv()[3:])
Bit4 = Signal.Type(intbv()[4:])
Bit7 = Signal.Type(intbv()[7:])
Byte = Signal.Type(intbv()[8:])
Word16 = Signal.Type(intbv()[16:])
Word32 = Signal.Type(intbv()[32:])


@container()
class AhbManager:
    """AHB-Lite, the side that starts the transfers"""
    _outputs = ['haddr', 'htrans', 'hwrite', 'hsize', 'hwdata', 'hwstrb']
    _inputs = ['hrdata', 'hready', 'hresp']
    _other = []

    def __init__(self):
        self.haddr = Word32()
        self.htrans = Bit2()
        self.hwrite = Bool()
        self.hsize = Bit3()
        self.hwdata = Word32()
        self.hwstrb = Bit4()
        self.hrdata = Word32()
        self.hready = Bool()
        self.hresp = Bool()


@container()
class AhbSubordinate:
    """AHB-Lite, the side that answers.  `hready` is the bus's ready, `hreadyout` this subordinate's"""
    _outputs = ['hrdata', 'hreadyout', 'hresp']
    _inputs = ['hsel', 'haddr', 'htrans', 'hwrite', 'hsize', 'hwdata', 'hwstrb', 'hready']
    _other = []

    def __init__(self):
        self.hsel = Bool()
        self.haddr = Word32()
        self.htrans = Bit2()
        self.hwrite = Bool()
        self.hsize = Bit3()
        self.hwdata = Word32()
        self.hwstrb = Bit4()
        self.hready = Bool()
        self.hrdata = Word32()
        self.hreadyout = Bool()
        self.hresp = Bool()


# SFR addresses without their top bit, as on the T51's SFR bus (80h = 0)
XID = 0x0F
XW0B0, XW0B1, XW0B2 = 0x11, 0x12, 0x13
XW1B0, XW1B1, XW1B2 = 0x14, 0x15, 0x16
XWCTL = 0x17
P2 = 0x20
CBL, CBH, XCCTL = 0x21, 0x22, 0x23
XIE, XMODE = 0x28, 0x29
DSEGL, DSEGH, DSEG1L, DSEG1H, SSEGL, SSEGH = 0x31, 0x32, 0x33, 0x34, 0x35, 0x36
XMIEH, XMIPL, XMIPH = 0x40, 0x41, 0x42
XSTAT = 0x58
XA0, XA1, XA2, XA3 = 0x61, 0x62, 0x63, 0x64
XOFL, XOFH, XCMD, XMST = 0x65, 0x66, 0x67, 0x68
XD0, XD1, XD2, XD3 = 0x71, 0x72, 0x73, 0x74
XMIEL = 0x78

ID = 0x51                       # XID reads this
CFG_ID = 0x58540001             # the control port's ID register
RT_FATAL = 0x0040               # two code addresses the status register reports
RT_BADJUMP = 0x0042

# sizes of a bus transfer
BYTE, HALF, WORD = 0, 1, 2
# XCMD: bits 1:0 size, then one bit each; the two top bits both set: a jump table lookup
CMD_WRITE, CMD_SEXT, CMD_ADDOF, CMD_INC = 2, 3, 4, 5
CMD_LOOKUP = 3

# reset values of the control port's registers
JTBASE = 0x8FC00000
TEXT_BASE = 0x80000000
