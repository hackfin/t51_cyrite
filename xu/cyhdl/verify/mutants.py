#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026, the powerdrive authors
"""Does the proof notice a mistake?  Each of these changes to a copy of the sources must make it fail.

    mutants.py REF.v"""
import concurrent.futures as cf
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
CHANGES = [
    ("xu.py", "if ~xwctl[1]:", "if ~xwctl[0]:"),
    ("xu.py", "linear[28:14] == 0", "linear[28:15] == 0"),
    ("xu.py", "xa + xof.signed()", "xa + xof"),
    ("xu.py", "(text_ofs < text_size)", "(text_ofs <= text_size)"),
    ("xu.py", "trst.next = ~run | (trst & (q_rq | ~bus_free))", "trst.next = ~run"),
    ("xu.py", "xa.next = xa + 2", "xa.next = xa + 4"),
    ("xu.py", "& ~movx_ok", ""),
    ("xu.py", "sa.next = sfr_addr", "sa.next = sfr_addr ^ 64"),
    ("xu.py", "p2.next = 0xFF", "p2.next = 0"),
    ("xu.py", "p2 = Signal(intbv(0xFF)[8:])", "p2 = Signal(intbv(0)[8:])"),
    ("xu_fetch.py", "want.next = concat(cbank, fa[15:12])", "want.next = concat(cbank, fa[14:11])"),
    ("xu_fetch.py", "        if inval:\n            valid.next = 0\n", ""),
    ("xu_fetch.py", "& done & (k == 7)", "& done & (k == 6)"),
    ("xu_bus.py", "q_strb.next = qstrb", "q_strb.next = 15"),
    ("xu_cfg.py", "rk.next = 6", "rk.next = 5"),
    ("xu_cfg.py", "copy_we[i].next = iram_wr & (iram_addr[2:0] == i)", "copy_we[i].next = iram_wr"),
    ("xu_ahb_slave.py", "owed.next = ~a.hwrite & ~rd_ready", "owed.next = ~rd_ready"),
    ("xu_ahb_slave.py", "done & ~bad      #", "done      #"),
]


def one(i):
    name, old, new = CHANGES[i]
    w = os.path.abspath(f"build/mutants/{i}")
    shutil.rmtree(w, ignore_errors=True)
    os.makedirs(w + "/src")
    for f in os.listdir(TOP):
        if f.endswith(".py"):
            shutil.copy(os.path.join(TOP, f), w + "/src")
    p = f"{w}/src/{name}"
    with open(p) as f:
        s = f.read()
    if s.count(old) != 1:
        return i, f"ERROR: {s.count(old)} places"
    with open(p, "w") as f:
        f.write(s.replace(old, new))
    r = subprocess.run([sys.executable, w + "/src/generate.py", "-o", w + "/xu.vhd"], capture_output=True, text=True)
    if r.returncode:
        return i, "ERROR: not generated: " + (r.stdout + r.stderr)[-200:]
    r = subprocess.run([sys.executable, os.path.join(HERE, "prove.py"), os.path.abspath(sys.argv[1]), w + "/xu.vhd", "--work", w + "/p"],
                       capture_output=True, text=True)
    bad = [x.split("unequal: ")[1] for x in r.stdout.splitlines() if "unequal: " in x]
    return i, "noticed: " + "; ".join(bad) if "NOT PROVED" in r.stdout and bad else "MISSED " + (r.stdout + r.stderr)[-300:]


def main():
    ok = 0
    with cf.ProcessPoolExecutor(4) as ex:
        for i, t in ex.map(one, range(len(CHANGES))):
            ok += t.startswith("noticed")
            print(f"{CHANGES[i][0]:16} {CHANGES[i][1].strip().splitlines()[0][:50]:52}{t[:110]}")
    print(f"{ok} of {len(CHANGES)} changes noticed")
    return ok != len(CHANGES)


if __name__ == "__main__":
    sys.exit(main())
