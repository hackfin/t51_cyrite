#!/usr/bin/env python3
"""ihx2hex.py PROG.ihx COMMON.hex BANK1.hex -- Intel HEX to $readmemh files: 0000h-7FFFh, and 8000h-FFFFh from its start"""
import sys

m = {}
for l in open(sys.argv[1]):
    b = bytes.fromhex(l[1:].strip())
    if b[3] == 0:
        for i, v in enumerate(b[4:-1]):
            m[(b[1] << 8 | b[2]) + i] = v
for name, lo, hi in ((sys.argv[2], 0, 0x8000), (sys.argv[3], 0x8000, 0x10000)):
    with open(name, 'w') as f:
        at = None
        for a in sorted(x for x in m if lo <= x < hi):
            if a != at:
                f.write('@%04x\n' % ((a - lo) + (0x88000 if lo else 0)))
            f.write('%02x\n' % m[a])
            at = a + 1
