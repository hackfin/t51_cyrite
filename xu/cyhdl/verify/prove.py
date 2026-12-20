#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026, the powerdrive authors
"""Prove that the generated extension unit and the Verilog one (xu/unit/xu.v of the branch extension-unit) are the same machine.

    prove.py REF.v GEN.vhd [--work DIR] [--par NAME=VALUE ...]      --par: parameters for the Verilog

Both are synthesised (ghdl, yosys) to one flat netlist.  The registers are cut open and paired by MAP, the memories are
taken out; what is left is combinational.  Two proofs (yosys, SAT), for all values of all inputs and registers:

  step    equal registers and equal memories give equal module outputs, equal next registers and equal memory accesses,
          for any inputs (`rst` is one of them)
  reset   with rst = 1 the next registers are equal whatever the registers were before

So after two clock edges with rst = 1 both do the same on every clock, for input sequences of any length, if the memories'
contents are equal then.  (The first edge makes the registers equal, the second the memories' output registers.)

Memories: what is written must be equal, and in a block RAM the read address.  In a distributed RAM (ASYNC) the two read
addresses may differ while nobody uses the data: what the generated unit then reads is another free value.

A register bit of the Verilog without a partner in MAP is left free.  Bits in ZERO are 0 in the Verilog, the registers in
NEVER do not take the value: not assumed but proved along (true after a reset, and true stays true).  A register of the
generated unit without a partner is an error."""
import argparse
import json
import os
import re
import subprocess
import sys

# the Verilog's register : the generated one
MAP = {
    "u": {"sa_r": "sa", "trst": "trst", "owner_tag": "owner", "chm_state": "chan", "ch_ea": "chan_a", "ch_cmd": "ccmd",
          "xd_a_r": "ma", "xd_seg_r": "mseg", "xd_mux_r_tag": "space_r", "xd_xrd": "movx_q", "xd_done": "movx_ok",
          "sf_mst[3]": "mst_mie", "sf_mst[7]": "mst_mpie",
          **{"sf_" + n: n for n in "xw0 xw1 xwctl p2 cbank xie mode lock dseg dseg1 sseg mie berr cmaperr xa xof xd".split()}},
    "u.bus": {"st_q_a": "q_a", "st_q_w": "q_w", "st_q_sz": "q_sz", "st_q_d": "q_d", "st_q_strb": "q_strb", "ph2_state": "state"},
    "u.fu": {"st_fa_r": "fa", "st_tag_r": "tag", "st_val_r": "hit_valid", "st_valid": "valid", "st_k": "k", "st_lbase": "fill_base",
             "st_lidx": "fill_line", "st_ltag": "fill_tag", "fs_state": "state"},
    "u.cg": {"st_c_run": "r_run", "st_c_cbase": "r_cbase", "st_c_jtbase": "r_jtbase", "st_c_text_base": "r_text_base",
             "st_c_cycle": "cycle", "st_pend": "ans_valid", "st_ra": "ra", "st_sh": "word", "st_rloc": "rlocal", "st_rk": "rk",
             "ls_state": "load", "st_la": "la", "st_ld": "ld", "st_ls": "ls", "st_k": "k", "st_loc": "wlocal",
             **{"st_c_" + n: n for n in "haltreq berrhalt modereq text_size extie bpaddr bpen".split()}},
    "u.cg.sl": {"addr": "addr", "write": "write", "size": "size", "owed": "owed", "ph_state": "state"},
}
INST = {"u": "", "u.bus": "inst_bus.", "u.fu": "inst_fetch.", "u.cg": "inst_control.", "u.cg.sl": "inst_control.inst_port."}
ZERO = {"u": ["sf_mst[0]", "sf_mst[1]", "sf_mst[2]", "sf_mst[4]", "sf_mst[5]", "sf_mst[6]"]}
NEVER = {"u.cg.sl.ph_state": 3, "u.bus.ph2_state": 3, "u.fu.fs_state": 3}
RAMS = {"u._meminst_0_lram": "inst_local_ram", "u.fu._meminst_0_crom": "inst_fetch.inst_common", "u.fu._meminst_1_ida": "inst_fetch.inst_words",
        "u.fu._meminst_2_itag": "inst_fetch.inst_tags", **{f"u.cg._meminst_{i}_sh{i}": f"inst_control.inst_copy_{i}" for i in range(4)}}
ASYNC = ["inst_fetch.inst_tags"] + [f"inst_control.inst_copy_{i}" for i in range(4)]
RAMPORT = {"rd0_addr": "raddr", "rd0_data": "rdata", "wr0_we": "we", "wr0_addr": "waddr", "wr0_data": "wdata"}


def sh(cmd, cwd, ok=(0,)):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode not in ok:
        sys.exit(f"{' '.join(cmd)[:200]}\n{r.stdout[-1500:]}{r.stderr[-1500:]}")
    return r.stdout


def flat(w, name, read, rams):
    """-> the flat netlist, its memories left as instances"""
    sh(["yosys", "-q", "-p", f"{read}; proc; blackbox {rams}; flatten; opt_expr; opt_clean; write_json {name}.json"], w)
    with open(os.path.join(w, name + ".json")) as f:
        j = json.load(f)
    return next(m for m in j["modules"].values() if any(c["type"] == "$dff" for c in m["cells"].values()))


def opened(m):
    """registers and memories cut -> (ports, {register bit name: (q, d)})"""
    bits = [b for n in m["netnames"].values() for b in n["bits"] if isinstance(b, int)]
    q2d = {}
    clk = m["ports"]["clk"]["bits"]
    for n, c in list(m["cells"].items()):
        if "ff" in c["type"] or "latch" in c["type"] or c["type"].startswith("$mem"):
            if c["type"] != "$dff" or c["connections"]["CLK"] != clk or not int(c["parameters"]["CLK_POLARITY"], 2):
                sys.exit(f"{n}: a {c['type']}, only registers on the rising clk are expected")
            q2d.update(zip(c["connections"]["Q"], c["connections"]["D"]))
            del m["cells"][n]
    ram = {}
    for n, c in list(m["cells"].items()):
        if not c["type"].startswith("$") or c["type"].startswith("$paramod"):
            ram[n] = c["connections"]
            del m["cells"][n]
    regs = {}
    for n, x in m["netnames"].items():
        if not x.get("hide_name"):
            for i, b in enumerate(x["bits"]):
                if b in q2d:
                    regs[f"{n}[{i}]"] = (b, q2d[b])
    return m, regs, ram, q2d, max(bits)


def pairs(reg):
    """{bit of the Verilog: bit of the generated unit}"""
    out = {}
    for inst, t in MAP.items():
        for a, b in t.items():
            for n in reg:
                if n.startswith(f"{inst}.{a}[") and "[" not in a:
                    out[n] = INST[inst] + b + n[n.rindex("["):]
            if "[" in a:
                out[f"{inst}.{a}"] = INST[inst] + b + "[0]"
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref")
    ap.add_argument("gen")
    ap.add_argument("--work", default="build/prove")
    ap.add_argument("--par", action="append", default=[], metavar="NAME=VALUE")
    a = ap.parse_args()
    w = os.path.abspath(a.work)
    os.makedirs(w, exist_ok=True)
    for f in os.listdir(w):
        if f.endswith((".cf", ".json", ".log")):
            os.remove(os.path.join(w, f))
    sh(["ghdl", "-a", "--std=08", os.path.abspath(a.gen)], w)
    with open(os.path.join(w, "gate.v"), "w") as f:
        f.write(sh(["ghdl", "--synth", "--std=08", "--out=verilog", "xu"], w))
    par = " ".join(f"-chparam {p.split('=')[0]} {p.split('=')[1]}" for p in a.par)
    gold = flat(w, "gold", f"read_verilog {os.path.abspath(a.ref)}; hierarchy -check -top xu {par}", "*xu_ram_* *xu_common_ram*")
    gate = flat(w, "gate", "read_verilog gate.v; hierarchy -check -top xu", "ram_*")
    g, gr, gm, gq, _ = opened(gold)
    h, hr, hm, hq, _ = opened(gate)
    pair = {x: y for x, y in pairs(gr).items() if x in gr and y in hr}
    zero = {f"{i}.{n}" for i, t in ZERO.items() for n in t} & set(gr)
    lost = sorted({n[:n.rindex("[")] for n in set(hr) if hr[n][0] not in {hr[y][0] for y in pair.values()}})
    if lost:
        sys.exit("generated registers without a partner: " + ", ".join(lost))
    covered = {gr[x][0] for x in pair} | {gr[x][0] for x in zero}
    free = sorted({n[:n.rindex("[")] for n in gr if gr[n][0] not in covered and n.startswith("u.") and not re.search(r"\._t\d", n)})
    if set(RAMS) != set(gm) or set(RAMS.values()) != set(hm):
        sys.exit(f"memories differ: {sorted(gm)} {sorted(hm)}")

    # both modules get ports: I inputs, Q registers (and R, the Verilog's bits of their own), M memory outputs; what is checked as outputs
    ck, names = {"gold": [], "gate": []}, []

    def check(name, x, y):
        ck["gold"].append(x), ck["gate"].append(y), names.append(name)
    inputs = [n for n, p in g["ports"].items() if p["direction"] == "input"]
    pg, ph = {k.lower(): v for k, v in g["ports"].items()}, {k.lower(): v for k, v in h["ports"].items()}
    if {k: (v["direction"], len(v["bits"])) for k, v in pg.items()} != {k: (v["direction"], len(v["bits"])) for k, v in ph.items()}:
        sys.exit("the ports differ")
    for n, p in pg.items():
        if p["direction"] == "output":
            check(n, p["bits"], ph[n]["bits"])
    seen, qg, qh = {}, [], []
    regbits = []
    for x, y in pair.items():
        k = (gr[x][0], hr[y][0])
        if k in seen:
            continue
        seen[k] = 1
        qg.append(k[0]), qh.append(k[1]), regbits.append((x, gr[x][1], hr[y][1]))
    if len(set(qg)) != len(qg) or len(set(qh)) != len(qh):
        sys.exit("a register is paired twice")
    nout = len(names)
    byreg = {}
    for x, dg, dh in regbits:
        byreg.setdefault(x[:x.rindex("[")], []).append((dg, dh))
    for n, b in byreg.items():
        check("reg " + n, [p[0] for p in b], [p[1] for p in b])
    zg = {gr[n][0]: gr[n][1] for n in zero}
    nreg = len(names)
    if zg:
        check("zero", list(zg.values()), ["0"] * len(zg))
    mg, mh = [], []
    cond, loose, raddr = {}, {}, {}                         # check: its write enable; async memory: its bits in M; its raddr check
    for x, y in RAMS.items():
        c = {RAMPORT[p]: b for p, b in gm[x].items() if p in RAMPORT}
        if sorted(c) != sorted(p for p in hm[y] if p != "clk"):
            sys.exit(f"{x}: ports")
        if y in ASYNC:
            loose[y] = (len(mg), len(mg) + len(c["rdata"]))
        raddr[y] = len(names)
        mg += c["rdata"]
        mh += hm[y]["rdata"]
        for p in ("raddr", "we", "waddr", "wdata"):
            if p in ("waddr", "wdata"):
                cond[len(names)] = len(names) - (1 if p == "waddr" else 2)          # these count in a write
            check(f"{y} {p}", c[p], hm[y][p])
    own = sorted({b for b in gq if b not in set(qg) and b not in zg})
    spec = {"gold": (g, pg, qg, mg, own), "gate": (h, ph, qh, mh, [])}
    for side, (m, p, q, r, o) in spec.items():
        ports = {"I": {"direction": "input", "bits": [b for n in sorted(inputs) for b in p[n]["bits"]]}, "Q": {"direction": "input", "bits": q},
                 "M": {"direction": "input", "bits": r}, "C": {"direction": "output", "bits": [b for c in ck[side] for b in c]}}
        if o:
            ports["R"] = {"direction": "input", "bits": o}
        cells = dict(m["cells"])
        if side == "gold" and zg:
            for i, b in enumerate(zg):                                                # the bits that are 0
                cells[f"zero{i}"] = {"type": "$_BUF_", "parameters": {}, "attributes": {}, "port_directions": {"A": "input", "Y": "output"},
                                     "connections": {"A": ["0"], "Y": [b]}}
        und = [b for c in ck[side] for b in c if b == "x"]
        if und:
            sys.exit(f"{side}: undefined outputs")
        with open(os.path.join(w, side + "_c.json"), "w") as f:
            json.dump({"modules": {side: {"attributes": {"top": 1} if side == "gold" else {}, "ports": ports, "cells": cells, "netnames": {}}}}, f)
    wi, wq, wm = sum(len(pg[n]["bits"]) for n in inputs), len(qg), len(mg)
    wc = [len(c) for c in ck["gold"]]
    at = [sum(wc[:i]) for i in range(len(wc))]
    rst = [b for n in sorted(inputs) for b in [n] * len(pg[n]["bits"])].index("rst")
    own_p = f", .R(R{{}})" if own else ""
    eq = []
    for i in range(len(wc)):
        s = f"[{at[i] + wc[i] - 1}:{at[i]}]"
        e = f"G{s} == H{s}"
        if i in cond:
            e = f"!G[{at[cond[i]]}] | ({e})"
        if i in [raddr[y] for y in loose]:
            e = "1'b1"
        eq.append(f"  assign ok[{i}] = {e};")
    # the generated unit's memory outputs: the same, but free where a distributed RAM is read at another address
    part = lambda i: f"[{at[i] + wc[i] - 1}:{at[i]}]"
    same = [f"  wire [{wm - 1}:0] S;"]
    k = 0
    for y, (lo, hi) in sorted(loose.items(), key=lambda t: t[1]) + [("", (wm, wm))]:
        if lo > k:
            same.append(f"  assign S[{lo - 1}:{k}] = {{{lo - k}{{1'b1}}}};")
        if hi > lo:
            same.append(f"  assign S[{hi - 1}:{lo}] = {{{hi - lo}{{G{part(raddr[y])} == H{part(raddr[y])}}}}};")
        k = hi
    now, then = [], []
    for n, v in NEVER.items():
        i = names.index("reg " + n)
        q = [qg.index(gr[f"{n}[{j}]"][0]) for j in range(wc[i])]
        now.append("{" + ", ".join(f"Q[{j}]" for j in reversed(q)) + f"}} != {v}")
        then.append(f"G{part(i)} != {v}")
    now, then = " & ".join(f"({x})" for x in now), " & ".join(f"({x})" for x in then)
    regs = range(nout, nreg + (1 if zg else 0))
    with open(os.path.join(w, "miter.v"), "w") as f:
        f.write(f"""module step(input [{wi - 1}:0] I, input [{wq - 1}:0] Q, input [{wm - 1}:0] M, M2, input [{max(len(own), 1) - 1}:0] R, output [{len(wc) - 1}:0] ok, output good);
  wire [{sum(wc) - 1}:0] G, H;
  gold g(.I(I), .Q(Q), .M(M){own_p.format('')}, .C(G));
  gate h(.I(I), .Q(Q), .M((S & M) | (~S & M2)), .C(H));
{chr(10).join(same)}
{chr(10).join(eq)}
  assign good = !({now}) | (&ok & {then});
endmodule
module reset(input [{wi - 1}:0] I, input [{wq - 1}:0] Q, Q2, input [{wm - 1}:0] M, M2, input [{max(len(own), 1) - 1}:0] R, output [{len(wc) - 1}:0] ok, output good);
  wire [{sum(wc) - 1}:0] G, H;
  wire [{wi - 1}:0] J = I | ({wi}'d1 << {rst});
  gold g(.I(J), .Q(Q), .M(M){own_p.format('')}, .C(G));
  gate h(.I(J), .Q(Q2), .M(M2), .C(H));
{chr(10).join(eq)}
  assign good = &ok[{regs[-1]}:{regs[0]}] & {then};
endmodule
""")
    bad = 0
    for top in ("step", "reset"):
        t = sh(["yosys", "-p", "read_json gold_c.json; read_json gate_c.json; read_verilog miter.v; "
                f"hierarchy -check -top {top}; flatten; opt -fast; sat -timeout 1800 -prove good 1 -show ok -dump_json {top}.cex.json {top}"], w)
        with open(os.path.join(w, top + ".log"), "w") as f:
            f.write(t)
        good = "SAT proof finished - no model found: SUCCESS!" in t
        bad |= not good
        print(f"{top:6}{'PROVED' if good else 'NOT PROVED'}")
        if not good:
            v = re.findall(r"\\ok\s.*?([01]{%d})\s*$" % len(wc), t, re.M)
            use = range(len(wc)) if top == "step" else regs
            print("      unequal: " + ", ".join(names[i] for i in use if v and v[0][::-1][i] == "0") if v else t[-600:])
    print(f"      {nout} outputs, {wq} register bits in {nreg - nout} registers, {len(RAMS)} memories"
          + (f"; free in the Verilog: {', '.join(free)}" if free else ""))
    return bad


if __name__ == "__main__":
    sys.exit(main())
