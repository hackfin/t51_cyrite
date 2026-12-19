#!/usr/bin/env python3
# rename script for the gate: strip a wrapper prefix (env STRIP), then the map files' `ours theirs` pairs, at the top
# and inside any flattened instance (`alu.md.`); `ours` may end in `[]` to map every word of a memory
import json, os, sys
js = json.load(open(sys.argv[1])); names = js["modules"][sys.argv[2]]["netnames"]
strip = os.environ.get("STRIP", "")
pairs = []
for f in sys.argv[3:]:
    for l in open(f):
        l = l.split("#")[0].split()
        if len(l) == 2: pairs.append(l)
out = []
taken = set(names)
for n in sorted(names):
    if n.startswith("$"): continue
    m = n[len(strip):] if strip and n.startswith(strip) else n
    for a, b in pairs:
        if a.endswith("[]"):
            a0 = a[:-2]
            if m.startswith(a0 + "[") or ("." + a0 + "[") in m:
                k = m.rindex(a0 + "[")
                m = m[:k] + b + m[k + len(a0):]
                break
        elif m == a or m.endswith("." + a):
            m = m[:len(m) - len(a)] + b
            break
    if m != n and m in taken: m = n                  # the wrapper's own port of that name: keep the inner one apart
    if m != n:
        taken.add(m)
        q = lambda s: ("\\" + s) if not (s[0].isalpha() or s[0] == "_") or any(c in s for c in ".[]:") else s
        out.append("rename %s %s" % (q(n), q(m)))
print("\n".join(out))
