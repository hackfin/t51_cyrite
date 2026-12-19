#!/usr/bin/env python3
"""pdload.py -- the powerdrive loader and debugger (spec/abi_changes_hw.md H2-H4) over the board's debug link.

The board's debug bus 0 (UDP port 0x8E92, the same datagrams over JTAG) is a bus master on the T51's own 32-bit bus:
the DDR (0x8000_0000, uncached alias 0xA000_0000), the devices, and the XU's configuration port (XUCFG_BASE
0x1004_0000: CTRL, STATUS, PCSNAP, the common-area load window at +0x8000).  The transport is l8net's
(use/system/l8/net/host): `--udp IP` (the EMAC's debug queue, default 192.168.77.50) or `--jtag` (BSCANE2 USER2
through l8net.jtag_proxy, which must be running: `make -C board/arty link`).

    pdload.py [--udp IP | --jtag] status                 CTRL, STATUS, PCSNAP, cycle count
    pdload.py ... reset | run | halt | resume            CTRL.RUN = 0 / 1, CTRL.HALTREQ = 1 / 0
    pdload.py ... load IMAGE [--run] [--mode t51|polled] [--verify]
    pdload.py ... peek ADDR [N]  |  poke ADDR WORD [WORD ...]  |  pokeb ADDR BYTE ...
    pdload.py ... bench [KB]                             the load rate: KB of DDR written (and read back)
    pdload.py ... [--image PROG.ihx] [--map PROG.map] hold | cont | step [N] | regs | iram | break [ADDR ...|off] |
                  trace [N|jumps|all|from ADDR|clear]    the debugger of a CORE=t51-debug bitstream (pddbg.py)
(the console stays on the USB-UART: `make -C board/arty term`)

IMAGE is an Intel HEX (sdld / sdcc, banked as abi.md T5: 0000h-7FFFh the common area, bank n linked at
n * 10000h + 8000h) or a JSON manifest:

    { "mode": "t51",                         "t51" (CTRL.MODEREQ = 1) | "polled"
      "entry": 0,                            optional: a 16-bit common-area address; != 0 writes LJMP entry at 0000h
      "cbase": "0x8F000000",                 optional: XUCFG CBASE (bank 0's physical base)
      "load": [ { "hex": "prog.ihx" },                        banked HEX as above
                { "hex": "bank3.ihx", "bank": 3 },             a HEX of ONE bank (addresses 8000h-FFFFh, or 0-7FFFh)
                { "hex": "data.ihx", "phys": "0x80100000" },   a HEX placed at a physical address (its addresses added)
                { "bin": "blob.bin", "phys": "0x80200000" } ] }

Loading: CTRL.RUN = 0 (the T51 held in reset: its I-cache invalidated, the EMAC's CPU channel stopped), the common
area through the load window, the banks / data into DDR (read back with --verify), CBASE, then CTRL = MODEREQ | RUN
with --run.  The T51 always starts at 0000h.
"""
import argparse, json, os, struct, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from l8net.ethmaster import EthMaster          # noqa: E402
from l8net.udp4 import Udp4                    # noqa: E402
from l8net.jtag import Jtag                    # noqa: E402

XUCFG = 0x10040000
CTRL, STATUS, CBASE, PCSNAP, CYC_LO, CYC_HI, EXTIP = 0x004, 0x008, 0x010, 0x038, 0x030, 0x034, 0x020
LOADWIN = XUCFG + 0x8000
CTRL_RUN, CTRL_HALT, CTRL_BERRHALT, CTRL_MODEREQ = 1, 2, 4, 8
BUS0 = 0x8E92
DEF_IP = "192.168.77.50"
DEF_CBASE = 0x8F000000


def master(a, port=BUS0):
    if a.jtag:
        t = Jtag(port, timeout=a.timeout)
    else:
        t = Udp4(a.udp or DEF_IP, port, timeout=a.timeout)
    return EthMaster(t, tries=a.tries)


# ── images ──
def read_hex(path):
    """{address: byte} of an Intel HEX (types 00, 01, 02, 04)"""
    m, base = {}, 0
    for ln in open(path):
        ln = ln.strip()
        if not ln.startswith(":"):
            continue
        n, a, t = int(ln[1:3], 16), int(ln[3:7], 16), int(ln[7:9], 16)
        d = bytes.fromhex(ln[9:9 + 2 * n])
        if t == 0:
            for i, b in enumerate(d):
                m[base + a + i] = b
        elif t == 2:
            base = int.from_bytes(d, "big") << 4
        elif t == 4:
            base = int.from_bytes(d, "big") << 16
    return m


def runs(m):
    """runs [(start, bytes)] of a {address: byte} map, no two in one word (the gap inside a word filled with 0: the
    loads are word writes, a second one would zero the first one's bytes)"""
    out = []
    for a in sorted(m):
        if out and (out[-1][0] + len(out[-1][1]) - 1) >> 2 >= (a >> 2) - (a & 3 == 0 and out[-1][0] + len(out[-1][1]) == a):
            out[-1][1].extend(bytes(a - out[-1][0] - len(out[-1][1])))
            out[-1][1].append(m[a])
        else:
            out.append((a, bytearray([m[a]])))
    return out


class Image:
    """what goes where: `common` (32 KB, bytes by address), `phys` ({physical address: byte})"""

    def __init__(self):
        self.common, self.phys, self.mode, self.entry, self.cbase = {}, {}, "t51", 0, DEF_CBASE

    def add_banked(self, m):
        for a, b in m.items():
            if a < 0x8000:
                self.common[a] = b
            elif a < 0x10000:
                raise SystemExit(f"pdload: {a:#x}: the bank window 8000h-FFFFh unbanked (link banks at n*10000h+8000h, abi.md T5)")
            else:
                bank, off = a >> 16, a & 0xFFFF
                if off < 0x8000:
                    raise SystemExit(f"pdload: {a:#x}: bank {bank} below 8000h")
                self.phys[self.cbase + bank * 0x8000 + off - 0x8000] = b

    def add_bank(self, m, bank):
        for a, b in m.items():
            self.phys[self.cbase + bank * 0x8000 + (a & 0x7FFF)] = b

    def add_phys(self, m, at):
        for a, b in m.items():
            self.phys[at + a] = b


def load_image(path, a):
    img = Image()
    if path.endswith(".json"):
        j = json.load(open(path))
        d = os.path.dirname(os.path.abspath(path))
        img.mode = j.get("mode", "t51")
        img.entry = int(str(j.get("entry", 0)), 0)
        img.cbase = int(str(j.get("cbase", hex(DEF_CBASE))), 0)
        for e in j["load"]:
            if "bin" in e:
                data = open(os.path.join(d, e["bin"]), "rb").read()
                img.add_phys({i: b for i, b in enumerate(data)}, int(str(e["phys"]), 0))
                continue
            m = read_hex(os.path.join(d, e["hex"]))
            if "phys" in e:
                img.add_phys(m, int(str(e["phys"]), 0))
            elif "bank" in e:
                img.add_bank(m, int(e["bank"]))
            else:
                img.add_banked(m)
    else:
        img.add_banked(read_hex(path))
    if a.mode:
        img.mode = a.mode
    if img.entry and 0 not in img.common:
        img.common[0], img.common[1], img.common[2] = 0x02, img.entry >> 8, img.entry & 0xFF
    return img


def words_of(start, data):
    """(word address, [words]) covering bytes at `start`, padded with 0 to whole words"""
    lead = start & 3
    data = bytes(lead) + bytes(data)
    data += bytes(-len(data) % 4)
    return start - lead, list(struct.unpack(f"<{len(data) // 4}I", data))


def do_load(m, img, verify, run):
    t0 = time.time()
    m.write(XUCFG + CTRL, [CTRL_BERRHALT])                   # the T51 held: RUN = 0
    nb = 0
    if img.common:
        com = bytearray(0x8000)
        for a, b in img.common.items():
            com[a] = b
        top = (max(img.common) | 3) + 1
        m.write_many(LOADWIN, list(struct.unpack(f"<{top // 4}I", bytes(com[:top]))))
        nb += top
    for start, data in runs(img.phys):
        at, w = words_of(start, data)
        m.write_many(at, w)
        nb += 4 * len(w)
        if verify and m.read_many(at, len(w)) != w:
            raise SystemExit(f"pdload: verify failed at {at:#x}")
    m.write(XUCFG + CBASE, [img.cbase])
    ctl = CTRL_BERRHALT | (CTRL_MODEREQ if img.mode == "t51" else 0)
    m.write(XUCFG + CTRL, [ctl])
    dt = time.time() - t0
    print(f"loaded {nb} bytes in {dt:.2f} s ({nb / dt / 1e6:.3f} MB/s), mode {img.mode}")
    if run:
        m.write(XUCFG + CTRL, [ctl | CTRL_RUN])
        print("running")


def status(m):
    c, s, p = m.read(XUCFG + CTRL, 1)[0], m.read(XUCFG + STATUS, 1)[0], m.read(XUCFG + PCSNAP, 1)[0]
    lo, hi = m.read(XUCFG + CYC_LO, 2)
    xid = m.read(XUCFG, 1)[0]
    flags = [n for b, n in ((0, "halted"), (1, "BERR"), (2, "CMAPERR"), (3, "rt_fatal"), (4, "rt_badjump"), (5, "MODE=t51"), (6, "LOCK")) if s >> b & 1]
    print(f"XUID {xid:08x}  CTRL {c:x} (RUN {c & 1} HALTREQ {c >> 1 & 1} BERRHALT {c >> 2 & 1} MODEREQ {c >> 3 & 1})")
    print(f"STATUS {s:02x} {' '.join(flags)}  PC {p >> 16:04x}:{p & 0xFFFF:04x}  cycles {(hi << 32) | lo}")


def setctl(m, clr, set_):
    c = m.read(XUCFG + CTRL, 1)[0]
    m.write(XUCFG + CTRL, [(c & ~clr) | set_])


def bench(m, kb):
    import random
    n = kb * 256
    w = [random.getrandbits(32) for _ in range(n)]
    at = 0x8E000000                                           # the DMA area (soc.cfg RV_DMA_BASE)
    t0 = time.time()
    m.write_many(at, w)
    t1 = time.time()
    r = m.read_many(at, n)
    t2 = time.time()
    ok = r == w
    print(f"{kb} KB: write {kb / 1024 / (t1 - t0):.3f} MB/s ({t1 - t0:.2f} s), read {kb / 1024 / (t2 - t1):.3f} MB/s "
          f"({t2 - t1:.2f} s), {'ok' if ok else 'MISMATCH'}")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--udp", metavar="IP", help=f"the board's debug IP (default {DEF_IP})")
    g.add_argument("--jtag", action="store_true", help="through l8net.jtag_proxy (127.0.0.1:0x8EF4)")
    ap.add_argument("--timeout", type=float, default=0.5)
    ap.add_argument("--tries", type=int, default=8)
    ap.add_argument("cmd")
    ap.add_argument("args", nargs="*")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--mode", choices=["t51", "polled"])
    ap.add_argument("--image", help="debugger: the program's Intel HEX, for the operands in the disassembly")
    ap.add_argument("--map", help="debugger: the linker's map, for names")
    a = ap.parse_args()
    m = master(a)
    c = a.cmd
    if c == "status":
        status(m)
    elif c == "reset":
        setctl(m, CTRL_RUN, 0)
    elif c == "run":
        setctl(m, CTRL_HALT, CTRL_RUN)
    elif c == "halt":
        setctl(m, 0, CTRL_HALT)
        status(m)
    elif c == "resume":
        setctl(m, CTRL_HALT, 0)
    elif c == "load":
        do_load(m, load_image(a.args[0], a), a.verify, a.run)
    elif c == "peek":
        at, n = int(a.args[0], 0), int(a.args[1], 0) if len(a.args) > 1 else 1
        for k, v in enumerate(m.read_many(at & ~3, n)):
            print(f"{(at & ~3) + 4 * k:08x}: {v:08x}")
    elif c == "poke":
        m.write(int(a.args[0], 0), [int(x, 0) for x in a.args[1:]])
    elif c == "pokeb":
        m.write_bytes(int(a.args[0], 0), bytes(int(x, 0) for x in a.args[1:]))
    elif c == "bench":
        sys.exit(0 if bench(m, int(a.args[0]) if a.args else 256) else 1)
    else:
        import pddbg
        if c not in pddbg.COMMANDS:
            ap.error(f"unknown command {c}")
        pddbg.command(m, c, a.args, pddbg.Program(read_hex(a.image) if a.image else None, a.map))


if __name__ == "__main__":
    main()
