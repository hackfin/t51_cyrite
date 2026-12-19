"""Jtag: the host's end of ONE PORT of the debug link over the FPGA's JTAG ([debug_jtagdbg-03]) -- through
jtag_proxy.py, which owns the cable and POLLS (the host shifts every bit, [debug_jtagdbg-02]).  The same `send` /
`recv` as Udp4 and Fx3: EthMaster, Events and the bench's driver run over it unchanged.

    m = EthMaster(Jtag(0x8E92));  ev = Events(Jtag(0x8E8E))"""
from .fx3 import Fx3

JTAG_PROXY = ("127.0.0.1", 0x8EF4)


class Jtag(Fx3):
    """the FX3's proxy shape (a datagram is the port, 2 bytes little endian, and the payload) on the JTAG proxy's port"""

    def __init__(self, port: int, proxy=JTAG_PROXY, timeout=0.5):
        super().__init__(port, proxy, timeout)
