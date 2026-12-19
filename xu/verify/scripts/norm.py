#!/usr/bin/env python3
# rename script for a yosys module: every public wire to its lowercase name, a ghdl variable `:NN.name` to `name`,
# minus a wrapper's prefix (env GSTRIP)
import json, os, re, sys
js = json.load(open(sys.argv[1])); mod = sys.argv[2]
names = js["modules"][mod]["netnames"]
seen = set(); out = []
for n in names:
    if n.startswith("$") or n.startswith("_"): continue
    m = n
    m = re.sub(r":\d+\.", "", m)
    m = m.lower()
    gs = os.environ.get("GSTRIP", "")                # a VHDL wrapper's instance prefix to drop (ref-wrap: c.)
    if gs and m.startswith(gs): m = m[len(gs):]
    m = re.sub(r"^generic_model\.", "", m)          # T51.vhd places the RAM in a generate block
    if m != n and m not in names:
        if m in seen: continue
        seen.add(m)
        out.append("rename %s%s %s" % ("\\" if not n[0].isalpha() else "", n, m))
print("\n".join(out))
