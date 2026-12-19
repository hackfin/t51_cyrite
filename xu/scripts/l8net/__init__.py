"""l8net: the host's end of the `system_net` page (lang/system/desc.md) -- datagrams to and
from a system's `udp6_port`, with no privilege and nothing configured."""
from .udp6 import (GROUP, GROUP_MAC, TARGET_MAC, TARGET_IP, checksum, frame, parse_frame, Datagram, Udp6)
from .udp4 import frame4, parse_frame4, arp_request, Udp4, BROADCAST_MAC, Datagram4, ArpReply
from .ethmaster import EthMaster, BusError, command, parse_reply, discover
from .find import find                                   # [debug_ethdbg-12]: the boards on the network (also `python3 -m l8net.find`)
from .fx3 import fx3_frame, parse_fx3, Fx3
from .uart import UartLink, UartPort, encode as uart_encode, Decoder as UartDecoder, crc16
from .events import Events
from .jtag import Jtag
from .spw import SpwTunnel, SpwPort, SPW_TUNNEL_PORT   # [debug_spwdbg-05]: SpaceWire through a tunnel
from .pipe import Pipe, StreamRx, StreamTx, Frame
