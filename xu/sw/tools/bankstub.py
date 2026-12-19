#!/usr/bin/env python3
"""bankstub.py -- code banking for sdcc -mt51 programs whose sources have no __banked ("linker veneers").

The T51 fetches 0000h-7FFFh from the common area and 8000h-FFFFh from code bank CBL (toolchain/doc/abi-t51.md);
a bank n is linked at n*10000h + 8000h.  Functions without __banked are called with a plain 16-bit LCALL, and
their 3-byte pointers {addr16, bank8} hold bank 0, so this tool does the banking on the assembler sources:

  1. every module is compiled with -S; its CSEG is cut into functions (SDCC's "; function NAME" header);
  2. functions of banked modules are packed into banks 1..n (module order, first fit, <= --bank-size);
     functions of --common modules, interrupt handlers (RETI) and __naked port code stay in the common area;
  3. a banked function F gets the real label F__bk (static: F__bkM<k>) in .area BANKn; every reference to
     F that is not a call from the same bank -- calls from other banks or the common area, and every
     address-taken use (function pointers, initialisers) -- goes to a STUB in the common area:
         F:  push CBL / mov CBL,#n / lcall F__bk / pop CBL / ret          (11 bytes, ~20 clocks)
     so function pointers stay 16-bit common addresses and work from any bank, and an interrupt or a task
     switch may happen anywhere (CBL is pushed on the IRAM stack, the port saves CBL per task).
  4. writes the rewritten .asm files, bankstubs.asm and a placement report.
     Sources compiled with --debug hold records `NAME$... ==.` (the address of a function or a C line, for sdcdb):
     the ones in front of a function's label move with the function.

usage: bankstub.py --out DIR --sdas sdas8051 [--bank-size N] [--first-bank 1] --common a.asm ... --banked b.asm ...
"""
import argparse, os, re, subprocess, sys, json

CBL = '0xA1'
IDENT = re.compile(r'\b(_[A-Za-z0-9_]+)\b')
RECORD = re.compile(r'^\s*[A-Za-z0-9_.$]+\s*==\s*\.\s*$')       # a debug record of sdcc --debug


class Chunk:
    def __init__(self, kind, lines, name=None, start=0):
        self.kind = kind            # 'raw' or 'func'
        self.lines = lines
        self.name = name            # function label (e.g. _foo)
        self.start = start          # first asm line number (1-based) of the label
        self.size = 0
        self.bank = 0               # 0 = common
        self.area_cseg = False


class Module:
    def __init__(self, path, banked):
        self.path = path
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.banked = banked
        self.lines = open(path).read().split('\n')
        self.globals = set()
        self.chunks = []
        self.funcs = {}            # label -> chunk
        self.parse()

    def parse(self):
        area = None
        cur = Chunk('raw', [])
        self.chunks.append(cur)
        pending = None
        for i, l in enumerate(self.lines):
            s = l.strip()
            m = re.match(r'\.globl\s+(\S+)', s)
            if m:
                self.globals.add(m.group(1))
            m = re.match(r'\.area\s+(\S+)', s)
            if m:
                area = m.group(1)
                if cur.kind == 'func':
                    cur = Chunk('raw', [])
                    self.chunks.append(cur)
                cur.lines.append(l)
                continue
            m = re.match(r';\s+function\s+(\S+)$', s)
            if m and area == 'CSEG':
                pending = '_' + m.group(1)
            m = re.match(r'(_[A-Za-z0-9_]+)::?$', s)
            if m and pending and m.group(1) == pending and area == 'CSEG':
                head = []                   # the debug records behind the last instruction belong to this function
                for k in range(len(cur.lines) - 1, -1, -1):
                    if RECORD.match(cur.lines[k]):
                        head.insert(0, cur.lines.pop(k))
                    elif cur.lines[k].split(';')[0].strip():
                        break
                cur = Chunk('func', head, pending, i + 1)
                self.chunks.append(cur)
                self.funcs[pending] = cur
                pending = None
            cur.lines.append(l)

    def sizes(self, sdas, tmp):
        """function sizes from an assembler listing of the unmodified module"""
        base = os.path.join(tmp, self.name + '_sz')
        with open(base + '.asm', 'w') as f:
            f.write('\n'.join(self.lines))
        r = subprocess.run([sdas, '-plosgff', '-o', base + '.rel', base + '.asm'], capture_output=True, text=True)
        if r.returncode:
            sys.exit('bankstub: %s does not assemble:\n%s' % (self.path, r.stdout + r.stderr))
        addr = {}
        area = None
        cseg_end = 0
        for l in open(base + '.lst'):
            n = re.match(r'\s*(\d+)$', l[34:39]) if len(l) >= 39 else None   # line number field, right-aligned
            if not n:
                continue
            ln = int(n.group(1))
            src = self.lines[ln - 1].strip() if ln - 1 < len(self.lines) else ''
            a = re.match(r'\.area\s+(\S+)', src)
            if a:
                area = a.group(1)
                continue
            m = re.match(r'^ {6}([0-9A-F]{6}) ', l)
            if m and area == 'CSEG':
                addr[ln] = int(m.group(1), 16)
        for l in open(base + '.rel'):
            p = l.split()
            if len(p) > 3 and p[0] == 'A' and p[1] == 'CSEG':
                cseg_end = int(p[3], 16)
        funcs = [c for c in self.chunks if c.kind == 'func']
        starts = [addr.get(c.start) for c in funcs]
        for k, c in enumerate(funcs):
            s = starts[k]
            e = cseg_end
            for j in range(k + 1, len(funcs)):
                if starts[j] is not None:
                    e = starts[j]
                    break
            c.size = (e - s) if s is not None else 0


def must_common(c):
    body = '\n'.join(c.lines)
    return re.search(r'^\s*reti\b', body, re.M) is not None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--sdas', default='sdas8051')
    ap.add_argument('--bank-size', type=lambda x: int(x, 0), default=0x7F00)
    ap.add_argument('--first-bank', type=int, default=1)
    ap.add_argument('--common', nargs='*', default=[])
    ap.add_argument('--banked', nargs='*', default=[])
    ap.add_argument('--hot', default=None, help='file: module label of banked functions to keep in the common area')
    ap.add_argument('--report', default=None)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tmp = os.path.join(a.out, 'sz')
    os.makedirs(tmp, exist_ok=True)

    mods = [Module(p, False) for p in a.common] + [Module(p, True) for p in a.banked]
    for m in mods:
        m.sizes(a.sdas, tmp)

    # ---- placement
    hot = set()
    if a.hot and os.path.exists(a.hot):
        hot = {tuple(l.split()) for l in open(a.hot) if l.strip() and l[0] != '#'}
    bank, used = a.first_bank, 0
    for m in mods:
        if not m.banked:
            continue
        for c in m.chunks:
            if c.kind != 'func' or must_common(c) or (m.name, c.name) in hot:
                continue
            if c.size > a.bank_size:
                sys.exit('bankstub: %s %s is %d bytes, larger than a bank' % (m.name, c.name, c.size))
            if used + c.size > a.bank_size:
                bank, used = bank + 1, 0
            c.bank = bank
            used += c.size
    nbanks = bank

    # ---- symbol table: label -> (module, chunk) ; statics are per module
    gfun = {}
    for m in mods:
        for name, c in m.funcs.items():
            if name in m.globals:
                gfun[name] = c
    info = {}               # id(chunk) -> (real, stub)
    for k, m in enumerate(mods):
        for name, c in m.funcs.items():
            if c.bank == 0:
                continue
            if name in m.globals:
                info[id(c)] = (name + '__bk', name)
            else:
                info[id(c)] = ('%s__bkM%d' % (name, k), '%s__stM%d' % (name, k))

    need = {}               # stub -> (real, bank)
    outs = []
    for k, m in enumerate(mods):
        statics = {n: c for n, c in m.funcs.items() if n not in m.globals}
        extra_globl = set()

        def target(tok):
            if tok in statics:
                return statics[tok]
            return gfun.get(tok)

        out = []
        for c in m.chunks:
            if c.kind == 'func' and c.bank:
                out.append('\t.area BANK%d (CODE)' % c.bank)
            caller = c.bank if c.kind == 'func' else 0
            for l in c.lines:
                code, sep, comment = l.partition(';')
                s = code.strip()
                if not s or '"' in l or RECORD.match(s) or s.startswith('.globl') or s.startswith('.area') or s.startswith('.module') or s.startswith('.optsdcc'):
                    out.append(l)
                    continue
                # the label of a banked function itself
                lm = re.match(r'^(_[A-Za-z0-9_]+)(::?)$', s)
                if lm and c.kind == 'func' and lm.group(1) == c.name and c.bank:
                    real = info[id(c)][0]
                    out.append(real + ':')
                    extra_globl.add(real)
                    continue
                ins = s.split(None, 1)
                is_call = ins[0] in ('lcall', 'ljmp') and len(ins) == 2

                def rep(mo):
                    tok = mo.group(1)
                    t = target(tok)
                    if t is None or t.bank == 0:
                        return tok
                    real, stub = info[id(t)]
                    if is_call and ins[1].strip() == tok and caller == t.bank:
                        extra_globl.add(real)
                        return real
                    need[stub] = (real, t.bank)
                    if stub != tok:
                        extra_globl.add(stub)
                    return stub
                newcode = IDENT.sub(rep, code)
                out.append(newcode + sep + comment)
            if c.kind == 'func' and c.bank:
                out.append('\t.area CSEG (CODE)')
        hdr = ['\t.globl %s' % g for g in sorted(extra_globl)]
        # put the extra .globl after the .module line
        for i, l in enumerate(out):
            if l.strip().startswith('.module'):
                out[i + 1:i + 1] = hdr
                break
        outs.append((m, out))

    # a banked global that needs no stub: its name is defined nowhere -> drop its .globl everywhere
    banked_names = set(v[1] for v in info.values())
    dead = banked_names - set(need)
    for m, out in outs:
        out = [l for l in out if not (l.strip().startswith('.globl') and l.split()[-1] in dead)]
        with open(os.path.join(a.out, m.name + '.asm'), 'w') as f:
            f.write('\n'.join(out))

    # real labels referenced only from stubs must be global in their module: done via extra_globl above
    # for the defining module (label rewrite); make sure every stub's real label is exported
    st = ['; bankstubs.asm -- generated by tools/bankstub.py: common-area entries of banked functions',
          '\t.module bankstubs', '\t.area CSEG (CODE)']
    for stub in sorted(need):
        real, b = need[stub]
        st += ['\t.globl %s' % real, '\t.globl %s' % stub,
               '%s:' % stub, '\tpush\t%s' % CBL, '\tmov\t%s,#%d' % (CBL, b),
               '\tlcall\t%s' % real, '\tpop\t%s' % CBL, '\tret']
    with open(os.path.join(a.out, 'bankstubs.asm'), 'w') as f:
        f.write('\n'.join(st) + '\n')

    rep = {'banks': nbanks, 'stubs': len(need), 'stub_bytes': 11 * len(need), 'modules': {}}
    per = {}
    for m in mods:
        mm = {}
        for c in m.chunks:
            if c.kind == 'func':
                mm[c.name] = [c.bank, c.size]
                per[c.bank] = per.get(c.bank, 0) + c.size
        rep['modules'][m.name] = mm
    rep['bank_bytes'] = {str(k): v for k, v in sorted(per.items())}
    if a.report:
        json.dump(rep, open(a.report, 'w'), indent=1)
    print('bankstub: %d banks, %d stubs (%d bytes); bytes per bank (0 = common C code): %s' %
          (nbanks, len(need), 11 * len(need), ', '.join('%d:%d' % kv for kv in sorted(per.items()))))


if __name__ == '__main__':
    main()
