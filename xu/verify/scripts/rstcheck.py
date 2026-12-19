#!/usr/bin/env python3
# rstcheck.py GOLD.json GATE.json GOLD_REN.ys GATE_REN.ys
#   The reset state.  Gold: the VHDL's asynchronous reset values, read from the netlist ($adff ARST_VALUE).  Gate:
#   simulated one clock with rst high (l8's synchronous reset; yosys sim -w writes the state back as init values).
#   Registers are paired by name after the renames the equivalence proof uses.  A bit the VHDL leaves undefined (x:
#   it has no reset) is free; every other paired bit must agree.  The proof runs with reset inactive from any
#   matched state: this closes that gap.
import json, sys
def ren(path):
    m = {}
    for l in open(path):
        p = l.split()
        if len(p) == 3 and p[0] == "rename": m[p[1].lstrip("\\")] = p[2].lstrip("\\")
    return m
def state(js, mod, rmap):
    md = json.load(open(js))["modules"][mod]; out = {}
    for n, w in md["netnames"].items():
        iv = w.get("attributes", {}).get("init")
        if iv is None or n.startswith("$"): continue
        nn = rmap.get(n, n); iv = iv[::-1]                      # LSB first
        for i in range(len(w["bits"])): out["%s[%d]" % (nn, i)] = iv[i] if i < len(iv) else "x"
    return out
def arst(js, mod, rmap):
    # the VHDL's asynchronous reset is exact in the netlist: an $adff's ARST_VALUE; any other flip-flop is free (x)
    md = json.load(open(js))["modules"][mod]; bit = {}; out = {}
    for n, w in md["netnames"].items():                        # every name of a bit (a register and its port)
        if n.startswith("$"): continue
        for i, b in enumerate(w["bits"]): bit.setdefault(b, []).append("%s[%d]" % (rmap.get(n, n), i))
    for c in md["cells"].values():
        if not c["type"].startswith(("$dff", "$adff", "$sdff", "$aldff", "$dffsr")): continue
        rv = c["parameters"].get("ARST_VALUE") if c["type"].startswith("$adff") else None
        for i, b in enumerate(c["connections"]["Q"]):
            for nm in bit.get(b, []): out[nm] = rv[::-1][i] if rv else "x"
    return out
g = arst(sys.argv[1], "gold", ren(sys.argv[3])); t = state(sys.argv[2], "gate", ren(sys.argv[4]))
pairs = sorted(set(g) & set(t)); bad = [n for n in pairs if g[n] in "01" and t[n] != g[n]]
free = sum(1 for n in pairs if g[n] not in "01")
print("reset state: %d paired bits, %d agree, %d free (no reset in the VHDL), %d differ" %
      (len(pairs), len(pairs) - len(bad) - free, free, len(bad)))
for n in bad[:40]: print("  %-30s VHDL %s  ours %s" % (n, g[n], t[n]))
sys.exit(1 if bad or not pairs else 0)
