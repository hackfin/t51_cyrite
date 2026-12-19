#!/usr/bin/env python3
"""netpeer.py -- a small userspace TCP/IP peer on the other end of the simulated EMAC (no root, no tap):
Ethernet + ARP + IPv4 + a DHCP server (offers 192.168.77.51) + one TCP client with a telnet layer.
Frames in: Peer.rx(frame) (from the EMAC model's TX); frames out: Peer.tx callback (into the EMAC's RX)."""
import struct

BCAST = b'\xff' * 6


def csum(b):
    if len(b) & 1:
        b += b'\0'
    s = sum(struct.unpack('!%dH' % (len(b) // 2), b))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return (~s) & 0xFFFF


def ip2b(s):
    return bytes(int(x) for x in s.split('.'))


class Peer:
    def __init__(self, tx, mac=b'\x02\x00\x00\x00\x00\xfe', ip='192.168.77.1', lease_ip='192.168.77.51'):
        self.tx = tx
        self.mac, self.ip, self.lease = mac, ip2b(ip), ip2b(lease_ip)
        self.board_mac = None
        self.board_ip = None
        self.log = []
        self.ipid = 1
        # tcp client
        self.state = 'CLOSED'
        self.lport, self.rport = 40023, 23
        self.snd_nxt = 1000
        self.rcv_nxt = 0
        self.rxbuf = bytearray()          # telnet payload, IAC removed
        self.iac = b''
        self.unacked = []                 # [seq, flags, data, time sent]: resent after RTO (a real peer's TCP)
        self.now = lambda: 0.0            # simulated seconds, set by the test
        self.retrans = 0
        self.dhcp_done = False
        self.dhcp_on = True

    # ---- ethernet / ip
    def eth(self, dst, typ, payload):
        f = dst + self.mac + struct.pack('!H', typ) + payload
        if len(f) < 60:
            f += b'\0' * (60 - len(f))
        self.tx(f)

    def ipv4(self, dst_mac, dst_ip, proto, payload, src_ip=None):
        src_ip = src_ip or self.ip
        h = struct.pack('!BBHHHBBH4s4s', 0x45, 0, 20 + len(payload), self.ipid, 0, 64, proto, 0, src_ip, dst_ip)
        self.ipid += 1
        h = h[:10] + struct.pack('!H', csum(h)) + h[12:]
        self.eth(dst_mac, 0x0800, h + payload)

    bad_sums = 0                              # packets from the board dropped for a wrong checksum

    def rx(self, f):
        if len(f) < 14:
            return
        typ = struct.unpack('!H', f[12:14])[0]
        if typ == 0x0806:
            self.arp(f[14:], f[6:12])
        elif typ == 0x0800:
            self.ip_in(f[14:], f[6:12])

    def arp(self, p, src_mac):
        op = struct.unpack('!H', p[6:8])[0]
        sha, spa, tpa = p[8:14], p[14:18], p[24:28]
        if op == 1 and tpa == self.ip:
            r = struct.pack('!HHBBH', 1, 0x0800, 6, 4, 2) + self.mac + self.ip + sha + spa
            self.eth(sha, 0x0806, r)
            self.log.append('arp reply to %s' % '.'.join(map(str, spa)))
        if op in (1, 2) and spa == self.board_ip:
            self.board_mac = sha

    def ip_in(self, p, src_mac):
        ihl = (p[0] & 15) * 4
        tot = struct.unpack('!H', p[2:4])[0]
        proto, src, dst = p[9], p[12:16], p[16:20]
        body = p[ihl:tot]
        # a real host drops a wrong checksum without a word: so does this one, and it says so
        ph = src + dst + struct.pack('!BBH', 0, proto, len(body))
        bad = 'IP header' if csum(p[:ihl]) else \
              'TCP' if proto == 6 and csum(ph + body) else \
              'UDP' if proto == 17 and body[6:8] != b'\0\0' and csum(ph + body) else \
              'ICMP' if proto == 1 and csum(body) else None
        if bad:
            if not self.bad_sums:
                print('PEER DROPS a packet: bad %s checksum, header %s' % (bad, p[:ihl].hex()))
            self.bad_sums += 1
            return
        if proto == 17:
            sp, dp = struct.unpack('!HH', body[:4])
            if dp == 67:
                self.dhcp(body[8:], src_mac)
        elif proto == 6 and src == self.board_ip:
            self.tcp_in(body)
        elif proto == 1 and body[0] == 0:
            self.log.append('icmp echo reply')

    # ---- dhcp server
    def dhcp(self, b, src_mac):
        if b[0] != 1 or not self.dhcp_on:
            return
        xid, chaddr = b[4:8], b[28:34]
        opts = b[240:]
        mt = None
        i = 0
        while i < len(opts) and opts[i] != 255:
            if opts[i] == 0:
                i += 1
                continue
            if opts[i] == 53:
                mt = opts[i + 2]
            i += 2 + opts[i + 1]
        if mt not in (1, 3):
            return
        reply = 2 if mt == 1 else 5
        r = struct.pack('!BBBB4sHH4s4s4s4s', 2, 1, 6, 0, xid, 0, 0x8000, b'\0' * 4, self.lease, self.ip, b'\0' * 4)
        r += chaddr + b'\0' * 10 + b'\0' * 192 + b'\x63\x82\x53\x63'
        r += bytes([53, 1, reply, 54, 4]) + self.ip + bytes([51, 4]) + struct.pack('!I', 3600)
        r += bytes([1, 4, 255, 255, 255, 0, 3, 4]) + self.ip + b'\xff'
        udp = struct.pack('!HHHH', 67, 68, 8 + len(r), 0) + r
        ph = self.ip + b'\xff\xff\xff\xff' + struct.pack('!BBH', 0, 17, len(udp))
        udp = udp[:6] + struct.pack('!H', csum(ph + udp) or 0xFFFF) + udp[8:]
        self.board_mac = chaddr
        self.ipv4(BCAST, b'\xff\xff\xff\xff', 17, udp)
        self.log.append('dhcp %s' % ('offer' if reply == 2 else 'ack'))
        if reply == 5:
            self.board_ip = self.lease
            self.dhcp_done = True

    # ---- tcp client
    RTO = 0.25

    def tick(self):
        if self.unacked and self.now() - self.unacked[0][3] > self.RTO:
            for u in self.unacked:
                self.seg(u[1], u[2], u[0])
                u[3] = self.now()
                self.retrans += 1

    def seg(self, flags, data=b'', seq=None):
        seq = self.snd_nxt if seq is None else seq
        h = struct.pack('!HHIIBBHHH', self.lport, self.rport, seq, self.rcv_nxt, 5 << 4, flags, 4096, 0, 0)
        ph = self.ip + self.board_ip + struct.pack('!BBH', 0, 6, len(h) + len(data))
        c = csum(ph + h + data)
        h = h[:16] + struct.pack('!H', c) + h[18:]
        self.ipv4(self.board_mac, self.board_ip, 6, h + data)

    def connect(self):
        self.state = 'SYN_SENT'
        self.seg(0x02)
        self.unacked.append([self.snd_nxt, 0x02, b'', self.now()])
        self.snd_nxt += 1

    def send(self, data):
        if isinstance(data, str):
            data = data.encode()
        self.seg(0x18, data)
        self.unacked.append([self.snd_nxt, 0x18, data, self.now()])
        self.snd_nxt += len(data)

    def tcp_in(self, b):
        sp, dp, seq, ack, off, flags = struct.unpack('!HHIIBB', b[:14])
        data = b[(off >> 4) * 4:]
        if flags & 0x10:
            self.unacked = [u for u in self.unacked if u[0] + len(u[2]) + (u[1] >> 1 & 1) > ack]
        if self.state == 'SYN_SENT' and flags & 0x12 == 0x12:
            self.rcv_nxt = seq + 1
            self.state = 'ESTABLISHED'
            self.seg(0x10)
            self.log.append('tcp established')
            return
        if self.state != 'ESTABLISHED':
            return
        if data and seq == self.rcv_nxt:
            self.rcv_nxt += len(data)
            self.telnet(data)
            self.seg(0x10)
        elif data:
            self.seg(0x10)                    # duplicate / out of order: re-ack
        if flags & 1:
            self.rcv_nxt += 1
            self.seg(0x11)
            self.state = 'CLOSED'

    def telnet(self, data):
        out = []
        i = 0
        d = self.iac + data
        self.iac = b''
        while i < len(d):
            c = d[i]
            if c == 255:
                if i + 1 >= len(d):
                    self.iac = d[i:]
                    break
                cmd = d[i + 1]
                if cmd in (251, 252, 253, 254):
                    if i + 2 >= len(d):
                        self.iac = d[i:]
                        break
                    opt = d[i + 2]
                    if cmd == 251:            # WILL x -> DO x for ECHO / SGA
                        out.append(bytes([255, 253 if opt in (1, 3) else 254, opt]))
                    elif cmd == 253:          # DO x -> WONT
                        out.append(bytes([255, 252, opt]))
                    i += 3
                    continue
                if cmd == 255:
                    self.rxbuf.append(255)
                i += 2
                continue
            self.rxbuf.append(c)
            i += 1
        if out:
            self.send(b''.join(out))


class Screen:
    """minimal VT100: CUP, ED 2, SGR ignored, CR/LF/BS; enough for the calculator LCD"""
    def __init__(self, rows=24, cols=80):
        self.rows, self.cols = rows, cols
        self.clear()
        self.r = self.c = 0
        self.esc = ''

    def clear(self):
        self.buf = [[' '] * self.cols for _ in range(self.rows)]

    def feed(self, data):
        for ch in data.decode('latin-1'):
            if self.esc:
                self.esc += ch
                if self.esc == '\x1b[' or (self.esc.startswith('\x1b[') and not ch.isalpha()):
                    continue
                e, self.esc = self.esc, ''
                if e.endswith('H'):
                    p = e[2:-1].split(';')
                    self.r = int(p[0] or 1) - 1
                    self.c = int(p[1] or 1) - 1 if len(p) > 1 else 0
                elif e == '\x1b[2J':
                    self.clear()
                continue
            if ch == '\x1b':
                self.esc = ch
            elif ch == '\r':
                self.c = 0
            elif ch == '\n':
                self.r = min(self.r + 1, self.rows - 1)
            elif ch == '\b':
                self.c = max(0, self.c - 1)
            elif ch >= ' ':
                if self.r < self.rows and self.c < self.cols:
                    self.buf[self.r][self.c] = ch
                self.c += 1

    def text(self):
        return '\n'.join(''.join(r).rstrip() for r in self.buf).rstrip('\n')
