#!/usr/bin/env python3
"""pack.py -- the load image of a banked -mt51 program: ONE place that knows the format.

load.json is the manifest of ../scripts/pdload.py (toolchain/doc/abi-t51.md), one Intel HEX per region:
  common.hex   code 0000h-7FFFh
  bank_NNN.hex bank n at 8000h-FFFFh, loaded at CBASE + n*8000h.  Bank 0 = XINIT, the startup's initialiser data:
               pdload.py refuses it inside a banked HEX, so the .ihx itself is not loadable, only load.json is
sizes.txt: code per bank and data, from the linker map."""
import argparse, json, os, re

CBASE = 0x8F000000
COMMON_LOAD = 0x10040000 + 0x8000


def read_ihx(fn):
    mem, ext = {}, 0
    for l in open(fn):
        l = l.strip()
        if not l.startswith(':'):
            continue
        b = bytes.fromhex(l[1:])
        n, a, t = b[0], (b[1] << 8) | b[2], b[3]
        if t == 0:
            for i in range(n):
                mem[ext + a + i] = b[4 + i]
        elif t == 4:
            ext = ((b[4] << 8) | b[5]) << 16
        elif t == 2:
            ext = ((b[4] << 8) | b[5]) << 4
    return mem


def write_hex(fn, base, data):
    out, ext = [], None
    for off in range(0, len(data), 16):
        a = base + off
        if a >> 16 != ext:
            ext = a >> 16
            r = bytes([2, 0, 0, 4, ext >> 8, ext & 0xFF])
            out.append(':' + (r + bytes([(-sum(r)) & 0xFF])).hex().upper())
        chunk = data[off:off + 16]
        r = bytes([len(chunk), (a >> 8) & 0xFF, a & 0xFF, 0]) + chunk
        out.append(':' + (r + bytes([(-sum(r)) & 0xFF])).hex().upper())
    out.append(':00000001FF')
    open(fn, 'w').write('\n'.join(out) + '\n')


def map_areas(fn):
    ar = {}
    if not os.path.exists(fn):
        return ar
    for l in open(fn):
        m = re.match(r'^(\S+)\s+([0-9A-F]{8})\s+([0-9A-F]{8})\s+=\s+(\d+)\. bytes', l)
        if m:
            ar[m.group(1)] = (int(m.group(2), 16), int(m.group(4)))
    return ar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ihx', required=True)
    ap.add_argument('--map', default='')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    mem = read_ihx(a.ihx)
    regions = {}
    for addr in mem:
        if addr < 0x8000:
            regions.setdefault(('common', 0), []).append(addr)
        else:
            if (addr & 0xFFFF) < 0x8000:
                raise SystemExit('pack: code at %X outside the bank window' % addr)
            regions.setdefault(('bank', addr >> 16), []).append(addr)
    reg = []
    for (kind, n), addrs in sorted(regions.items(), key=lambda kv: (kv[0][0] != 'common', kv[0][1])):
        lo = 0 if kind == 'common' else n * 0x10000 + 0x8000
        hi = max(addrs) + 1
        data = bytes(mem.get(x, 0xFF) for x in range(lo, hi))
        if kind == 'common':
            if hi > 0x7F00:
                raise SystemExit('pack: common area ends at %X, above 7EFFh (T5)' % hi)
            fn, load = 'common.hex', COMMON_LOAD
        else:
            fn, load = 'bank_%03d.hex' % n, CBASE + n * 0x8000
        write_hex(os.path.join(a.out, fn), lo & 0xFFFF, data)
        reg.append({'kind': kind, 'bank': n, 'link': lo, 'load': '0x%08X' % load, 'size': len(data), 'file': fn})
    ar = map_areas(a.map)
    data = {k: ar[k][1] for k in ('XSEG', 'XISEG', 'DSEG', 'ISEG', 'BSEG', 'SSEG') if k in ar}
    j = {'mode': 't51', 'entry': 0, 'cbase': '0x%08X' % CBASE,
         'load': [{'hex': r['file']} if r['kind'] == 'common' else {'hex': r['file'], 'bank': r['bank']} for r in reg],
         'regions': reg, 'data': data}
    json.dump(j, open(os.path.join(a.out, 'load.json'), 'w'), indent=1)
    lines = ['region      link      load        bytes']
    tot = 0
    for r in reg:
        lines.append('%-10s %06X  %s  %6d' % (r['kind'] + ('' if r['kind'] == 'common' else ' %d' % r['bank']),
                                             r['link'], r['load'], r['size']))
        tot += r['size']
    lines.append('code total %d bytes in %d banks + common' % (tot, len(reg) - 1))
    lines.append('data: ' + ', '.join('%s %d' % kv for kv in data.items()))
    open(os.path.join(a.out, 'sizes.txt'), 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
