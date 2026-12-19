"""WHO IS THERE ([debug_ethdbg-12]): find the boards on the networks this host is on.

    from l8net import find
    find(timeout=1.0, bind_ip=None)  ->  [{"ip": "192.168.1.57", "mac": "02:00:4c:38:00:01", "id": "kx2-dbg", "dhcp": True}, …]
    python3 -m l8net.find [--timeout 1.0] [--bind 192.168.1.183] [--port 0x8E92]

The query is a UDP datagram to the debug port (0x8E92) whose payload begins `L8DBG-WHO`, sent to the limited broadcast
255.255.255.255 AND to the subnet broadcast of the interface (`bind_ip` chooses it: a laptop with a wired and a WiFi
address asks on one network at a time; without it every interface's subnet is asked).  A board with `discovery: 1`
answers unicast, from its own address:

    "L8DBG-IAM"  version (1)  MAC (6)  IP (4)  dhcp (1)  len (1)  id (len bytes)

Then `discover(ip)` / `EthMaster(Udp4(ip, 0x8E92))` as for a board whose address is known.  `find_all()` asks every
interface and keeps the boards without an address (0.0.0.0, `adopt: 1`); `adopt(board)` gives one a free address of
its interface's subnet ([debug_ethdbg-14]: WHO + "ADOPT" ip mask mac; `free_address` / `taken`: ARP-checked through
/proc/net/arp without root, else one ping).  `sock=` lets a program put
any socket-like object there (sendto / recvfrom / settimeout) -- a simulation's, or a test's."""
import argparse
import fcntl
import socket
import struct
import time

PORT = 0x8E92
WHO = b"L8DBG-WHO"
IAM = b"L8DBG-IAM"
VERSION = 1


def query() -> bytes:
    return WHO + bytes([VERSION])


def answer(mac: bytes, ip: bytes, dhcp: bool, ident: str) -> bytes:
    """what a board answers (a fake board's, and the reference for the hardware's bytes)"""
    i = ident.encode()
    return IAM + bytes([VERSION]) + mac + ip + bytes([1 if dhcp else 0, len(i)]) + i


HOW = {0: "fixed", 1: "lease", 2: "link-local", 3: "adopted"}          # an answer's byte 20 ([debug_ethdbg-14])


def adopt_query(ip: str, mask: str, mac: str = "00:00:00:00:00:00") -> bytes:
    """[debug_ethdbg-14]: WHO + "ADOPT" ip mask mac -- the board of `mac` (all zero: any) without a lease takes `ip`"""
    return query() + b"ADOPT" + socket.inet_aton(ip) + socket.inet_aton(mask) + bytes.fromhex(mac.replace(":", ""))


def parse_answer_full(p: bytes):
    """parse_answer + `how` (fixed / lease / link-local / adopted), None if it is none"""
    a = parse_answer(p)
    if a is not None:
        a["how"] = HOW.get(p[20], str(p[20]))
        a["dhcp"] = p[20] == 1
    return a


def parse_answer(p: bytes):
    """an answer's payload -> {ip, mac, id, dhcp, version}, None if it is none"""
    if len(p) < 22 or p[:9] != IAM:
        return None
    n = p[21]
    if len(p) < 22 + n:
        return None
    return {"ip": socket.inet_ntoa(p[16:20]), "mac": ":".join(f"{b:02x}" for b in p[10:16]),
            "id": p[22:22 + n].decode(errors="replace"), "dhcp": bool(p[20]), "version": p[9]}


def subnet_broadcast(ip: str, mask: str) -> str:
    a, = struct.unpack("!I", socket.inet_aton(ip))
    m, = struct.unpack("!I", socket.inet_aton(mask))
    return socket.inet_ntoa(struct.pack("!I", (a | (~m & 0xFFFFFFFF)) & 0xFFFFFFFF))


def interfaces():
    """[(name, ip, mask)] of this host's IPv4 interfaces (Linux ioctls; [] where they are not there)"""
    out = []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        for _, name in socket.if_nameindex():
            req = struct.pack("256s", name.encode()[:15])
            try:
                ip = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x8915, req)[20:24])        # SIOCGIFADDR
                mask = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x891B, req)[20:24])      # SIOCGIFNETMASK
            except OSError:
                continue
            out.append((name, ip, mask))
    finally:
        s.close()
    return out


def targets_for(bind_ip=None, ifs=None):
    """where the query goes: 255.255.255.255 and the subnet broadcast of bind_ip's interface (every non-loopback
    interface's without one)"""
    ifs = interfaces() if ifs is None else ifs
    out = ["255.255.255.255"]
    for _, ip, mask in ifs:
        if (bind_ip is None and not ip.startswith("127.")) or ip == bind_ip:
            b = subnet_broadcast(ip, mask)
            if b not in out:
                out.append(b)
    return out


def find(timeout=1.0, bind_ip=None, port=PORT, sock=None, targets=None, tries=2, raw=None):
    """the boards that answer within `timeout` s: [{ip, mac, id, dhcp}], one entry a board (sorted by ip); the query
    is sent `tries` times (spread over the first half of the wait).  `raw`: a list given here gets every answer as it
    came, [(src_ip, src_port, payload)]."""
    own = sock is None
    if own:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind((bind_ip or "", 0))
    if targets is None:
        targets = targets_for(bind_ip)
    found = {}
    try:
        end = time.monotonic() + timeout
        sends = [time.monotonic() + k * timeout / (2 * max(tries, 1)) for k in range(tries)]
        while True:
            now = time.monotonic()
            while sends and sends[0] <= now:
                sends.pop(0)
                for t in targets:
                    try:
                        sock.sendto(query(), (t, port))
                    except OSError:                                    # a target this interface cannot reach
                        pass
            left = min([end] + sends) - now
            if left <= 0 and not sends:
                break
            sock.settimeout(max(left, 0.001))
            try:
                p, (sip, sport) = sock.recvfrom(2048)
            except socket.timeout:
                if now >= end and not sends:
                    break
                continue
            if p is None:                                              # (a simulation's socket: nothing more will come)
                break
            if raw is not None:
                raw.append((sip, sport, p))
            a = parse_answer(p)
            if a is not None and sport == port:
                found[(a["ip"], a["mac"])] = {k: a[k] for k in ("ip", "mac", "id", "dhcp")}
    finally:
        if own:
            sock.close()
    return sorted(found.values(), key=lambda a: socket.inet_aton(a["ip"]))


def find_all(timeout=1.0, port=PORT, ifs=None, tries=2):
    """find() on EVERY interface (its own socket bound to the interface's address): [{ip, mac, id, dhcp, how, iface,
    host_ip, mask}] -- the board without an address (ip 0.0.0.0, a board with `adopt: 1`) included"""
    ifs = interfaces() if ifs is None else ifs
    out = {}
    for name, hip, mask in ifs:
        if hip.startswith("127."):
            continue
        raw = []
        try:
            find(timeout, hip, port, tries=tries, raw=raw)
        except OSError:
            continue
        for sip, sport, p in raw:
            a = parse_answer_full(p)
            if a is None or sport != port:
                continue
            a.update(iface=name, host_ip=hip, mask=mask)
            out.setdefault((a["mac"], name), a)
    return sorted(out.values(), key=lambda a: (a["iface"], a["mac"]))


def taken(ip: str, wait=0.6) -> bool:
    """is `ip` in use on a directly attached network?  Without root: a datagram to it makes the kernel ARP for it, then
    /proc/net/arp tells (flags 0x2: an answer came); where that table is not there, one ping"""
    import os
    import subprocess
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.sendto(b"", (ip, 9))
        s.close()
    except OSError:
        pass
    if os.path.exists("/proc/net/arp"):
        end = time.monotonic() + wait
        while time.monotonic() < end:
            time.sleep(0.1)
            with open("/proc/net/arp") as f:
                for line in f.read().splitlines()[1:]:
                    t = line.split()
                    if t and t[0] == ip and int(t[2], 16) & 2:
                        return True
        return False
    r = subprocess.run(["ping", "-n" if os.name == "nt" else "-c", "1", "-w" if os.name == "nt" else "-W", "1000" if os.name == "nt" else "1", ip],
                       capture_output=True)
    return r.returncode == 0


def free_address(host_ip: str, mask: str, avoid=(), is_taken=taken, tries=8) -> str:
    """a free address of host_ip's subnet, from the top down (the broadcast, host_ip, `avoid` skipped); None if none"""
    a, = struct.unpack("!I", socket.inet_aton(host_ip))
    m, = struct.unpack("!I", socket.inet_aton(mask))
    net, bc = a & m, (a | (~m & 0xFFFFFFFF)) & 0xFFFFFFFF
    k = 0
    for c in range(bc - 1, net, -1):
        ip = socket.inet_ntoa(struct.pack("!I", c))
        if c == a or ip in avoid:
            continue
        if not is_taken(ip):
            return ip
        k += 1
        if k >= tries:
            break
    return None


def adopt(board: dict, ip=None, port=PORT, timeout=1.0, sock=None, is_taken=taken):
    """[debug_ethdbg-14]: give `board` (a find_all entry without an address) a free address of its interface's subnet;
    the board answers from it -> the entry updated (ip, how "adopted"), or None"""
    ip = ip or free_address(board["host_ip"], board["mask"], is_taken=is_taken)
    if ip is None:
        return None
    own = sock is None
    if own:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind((board["host_ip"], 0))
    try:
        q = adopt_query(ip, board["mask"], board["mac"])
        end = time.monotonic() + timeout
        nxt = 0.0
        while time.monotonic() < end:
            if time.monotonic() >= nxt:
                for t in ("255.255.255.255", subnet_broadcast(board["host_ip"], board["mask"])):
                    try:
                        sock.sendto(q, (t, port))
                    except OSError:
                        pass
                nxt = time.monotonic() + timeout / 4
            sock.settimeout(0.05)
            try:
                p, (sip, sport) = sock.recvfrom(2048)
            except socket.timeout:
                continue
            a = parse_answer_full(p)
            if a and a["mac"] == board["mac"] and a["ip"] == ip:
                return dict(board, ip=ip, how=a["how"])
    finally:
        if own:
            sock.close()
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m l8net.find", description="find the l8 debug-link boards on this network")
    ap.add_argument("--timeout", type=float, default=1.0)
    ap.add_argument("--bind", default=None, help="this host's address on the network to ask (wired or WiFi)")
    ap.add_argument("--port", type=lambda s: int(s, 0), default=PORT)
    ap.add_argument("--all", action="store_true", help="every interface, the boards without an address too (find_all)")
    a = ap.parse_args(argv)
    if a.all:
        boards = find_all(a.timeout, a.port)
        for b in boards:
            print(f"{b['ip']:15}  {b['mac']}  {b['how']:10}  {b['iface']:10}  {b['id']}")
        if not boards:
            print("no board answered")
        return 0 if boards else 1
    boards = find(a.timeout, a.bind, a.port)
    for b in boards:
        print(f"{b['ip']:15}  {b['mac']}  {'dhcp ' if b['dhcp'] else 'fixed'}  {b['id']}")
    if not boards:
        print("no board answered")
    return 0 if boards else 1


if __name__ == "__main__":
    raise SystemExit(main())
