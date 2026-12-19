#!/usr/bin/env python3
"""mklk.py -- the sdld command file for a banked -mt51 image (no -M / -C: sdld's size checks reject code
above 64 KB, toolchain/doc/abi-t51.md).  Areas: HOME/GSINIT/CSEG/... from 0000h (common), XINIT at 8000h (the window
with CBL = 0, read once by the startup copy), BANKn at n*10000h + 8000h."""
import argparse, json
ap = argparse.ArgumentParser()
ap.add_argument('--out', required=True)
ap.add_argument('--ihx', required=True)
ap.add_argument('--libdir', required=True)
ap.add_argument('--placement', required=True)
ap.add_argument('--libs', nargs='*', default=[])
ap.add_argument('--rels', nargs='*', default=[])
ap.add_argument('--debug', action='store_true', help='write the .cdb for sdcdb (reads X.adb beside each X.rel)')
a = ap.parse_args()
nb = json.load(open(a.placement))['banks']
L = ['-muwx'] + ['-y'] * a.debug + ['-i %s' % a.ihx,
     '-b HOME = 0x0000', '-b XSEG = 0x4000', '-b PSEG = 0x4000', '-b ISEG = 0x0000', '-b BSEG = 0x0000',
     '-b XINIT = 0x8000']
L += ['-b BANK%d = 0x%X' % (n, n * 0x10000 + 0x8000) for n in range(1, nb + 1)]
L += ['-k %s' % a.libdir] + ['-l %s' % l for l in a.libs] + a.rels + ['-e']
open(a.out, 'w').write('\n'.join(L) + '\n')
