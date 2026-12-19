#!/usr/bin/env python3
"""run_sdcdb.py -- a scripted sdcdb session on a banked -mt51 program (spec/debug.md, phase D5)

Builds sdcdb/dbg*.c with sdcc -mt51 --debug, starts tools/pdsim51.py, gives sdcdb the commands of
session() and checks each answer against a Python model of the program: nothing here is recorded from
the tool. Passes:
  session   the simulator as target
  board     the same on a target with the limits of the debug core: 4 break points, internal RAM known
            only where the program has written it (boardlike.py)
  negative  the same session with one wrong expectation, for each of several kinds: each must FAIL
  stop      Ctrl-C in an endless loop, and a second pass over the program after it

usage: run_sdcdb.py [--bin DIR] [--sdcdb FILE] [--build DIR] [--backend MODULE[:ARG]] [-v]
  --backend   the session on this target instead (D6: the board), one pass
"""
import argparse
import os
import re
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.abspath(os.path.join(HERE, '..', '..'))
MODS = ('dbg', 'dbg_1', 'dbg_2')


def marks():
    m = {}
    for f in MODS:
        for n, line in enumerate(open(os.path.join(HERE, f + '.c')), 1):
            for k in re.findall(r'@(\w+)', line):
                assert k not in m
                m[k] = (f + '.c', n, line.split('/*')[0].strip())
    return m


# ---- what the program computes
def s16(v):
    return (v + 0x8000) % 0x10000 - 0x8000


def s32(v):
    return (v + 0x80000000) % 0x100000000 - 0x80000000


def mul(v, f):
    return s16(v * f + 1)


def sumto(n):
    return 0 if n <= 0 else n + sumto(n - 1)


def build(a):
    os.makedirs(a.build, exist_ok=True)
    cc = [os.path.join(a.bin, 'sdcc'), '-mt51', '--debug']
    for m in MODS:
        subprocess.run(cc + ['-c', os.path.join(HERE, m + '.c'), '-o', m + '.rel'], cwd=a.build, check=True,
                       timeout=120, stdin=subprocess.DEVNULL)
    subprocess.run(cc + ['-Wl-bBANK1=0x18000', '-Wl-bBANK2=0x28000'] + [m + '.rel' for m in MODS] +
                   ['-o', 'dbg.ihx'], cwd=a.build, check=True, timeout=120, stdin=subprocess.DEVNULL)


def entries(a):
    """function -> bank, from the linker's map"""
    r = {}
    for line in open(os.path.join(a.build, 'dbg.map')):
        m = re.match(r'(?:C:)?\s+([0-9A-F]{8})\s+_(mul|work|sumto|main)\s', line)
        if m:
            r[m.group(2)] = int(m.group(1), 16)
    return r


def session(a):
    """[(command, [pattern...])]: every pattern has to be in the answer, in this order"""
    L, E = marks(), entries(a)
    assert E['mul'] >> 16 == 1 and E['sumto'] >> 16 == 1 and E['work'] >> 16 == 2 and E['main'] < 0x8000

    def at(mark, func=None):                        # "where it is": function line (if new) + source line
        f, n, text = L[mark]
        src = r'(?m)^%d\t\s*%s' % (n, re.escape(text))
        return [r'\b%s ?\(\) at %s:%d\b' % (func, re.escape(f), n), src] if func else [src]

    def frame(i, func, mark):
        f, n, _ = L[mark]
        return r'(?m)^#%d  0x%04x[0-9a-f]{4} in %s \(\) at %s:%d$' % (i, E[func] >> 16, func, re.escape(f), n)

    val = lambda v: r'(?m)^\$\d+ = +%s\s*$' % re.escape(str(v))
    h = [mul(i + 4, 10) for i in range(3)]          # work (&gr, 3)
    t = sum(h)
    total1 = 100000 + t
    r2 = mul(t, -2)
    total2 = s32(total1 * r2)
    total3 = s32(total2 + sumto(3))
    return [
        ('break work', [r'Breakpoint 1 at 0x2[0-9a-f]{4}: file dbg_2\.c, line %d' % L['work_first'][1]]),
        ('run', [r'Breakpoint 1'] + at('work_first', 'work')),
        ('where', [frame(0, 'work', 'work_first'), frame(1, 'main', 'main_work')]),
        ('print n', [val(3)]),
        ('print total', [val(100000)]),             # a global
        ('print table', [val('{3,5,-7,11}')]),
        ('print table[2]', [val(-7)]),
        ('print gr.tag', [val('0x5a')]),            # a struct member
        ('print p->tag', [val('0x5a')]),            # through a 4-byte pointer
        ('print p->self->self->tag', [val('0x5a')]),
        ('print op', [r'0x%06x <mul>' % E['mul']]),  # a 3-byte function pointer
        ('break mul', [r'Breakpoint 2 at 0x1[0-9a-f]{4}: file dbg_1\.c, line %d' % L['mul_first'][1]]),
        ('continue', [r'Breakpoint 2'] + at('mul_first', 'mul')),
        ('where', [frame(0, 'mul', 'mul_first'), frame(1, 'work', 'work_mul'), frame(2, 'main', 'main_work')]),
        ('print v', [val(4)]),
        ('print f', [val(10)]),
        ('next', at('mul_second')),
        ('print r', [val(4 * 10)]),                 # a local on the external stack
        ('next', at('mul_ret')),
        ('print r', [val(mul(4, 10))]),
        ('step', at('mul_end')),
        ('step', at('work_mul', 'work')),           # out of the banked call
        ('next', at('work_add')),
        ('print p->hist[0]', [val(h[0])]),
        ('next', [r'for \(i = 0']),
        ('print t', [val(h[0])]),
        ('delete 2', [r'Deleted breakpoint 2']),
        ('next', at('work_mul')),
        ('print i', [val(1)]),
        ('step', at('mul_first', 'mul')),           # into the banked call
        ('print v', [val(1 + 4)]),
        ('up', [frame(1, 'work', 'work_mul')]),     # the caller's locals
        ('print i', [val(1)]),
        ('print t', [val(h[0])]),
        ('print *p', [r'tag = 0x5a, count = 0, sum = 0, hist = \{%d,0,0\}' % h[0]]),
        ('down', [frame(0, 'mul', 'mul_first')]),
        ('finish', [r'Run till exit'] + at('work_mul', 'work') + [r'Value returned is %d\b' % h[1]]),
        ('tbreak dbg_2.c:%d' % L['work_ret'][1], [r'Breakpoint 3 at 0x2']),
        ('continue', [r'Breakpoint 3'] + at('work_ret', 'work')),
        ('print p->sum', [val(t)]),
        ('print gr.hist', [val('{%d,%d,%d}' % tuple(h))]),
        ('finish', at('main_work', 'main') + [r'Value returned is %d\b' % t]),
        ('next', at('main_total')),
        ('next', at('main_op')),
        ('print total', [val(total1)]),
        ('step', at('mul_first', 'mul')),           # through the function pointer
        ('print v', [val(t)]),
        ('print f', [val(-2)]),
        ('finish', at('main_op', 'main') + [r'Value returned is %d\b' % r2]),
        ('next', at('main_lib')),
        ('step', at('main_sumto')),                 # not into the library's __mullong
        ('print total', [val(total2)]),
        ('break sumto', [r'Breakpoint 4']),
        ('condition 4 n == 1', []),
        ('next', [r'Breakpoint 4'] + at('sumto_first', 'sumto')),
        ('print n', [val(1)]),
        ('where', [frame(0, 'sumto', 'sumto_first'), frame(1, 'sumto', 'sumto_rec'),
                   frame(2, 'sumto', 'sumto_rec'), frame(3, 'main', 'main_sumto')]),
        ('up 2', [frame(2, 'sumto', 'sumto_rec')]),
        ('print mine', [val(3)]),                   # each activation has its own frame
        ('print n', [r'"n" is in a register that the call has overwritten']),
        ('frame 0', [frame(0, 'sumto', 'sumto_first')]),
        ('finish', at('sumto_rec', 'sumto') + [r'Value returned is %d\b' % sumto(1)]),
        ('print mine', [val(2)]),
        ('print n', [r'"n" is in a register that the call has overwritten']),
        ('finish', at('sumto_rec', 'sumto') + [r'Value returned is %d\b' % sumto(2)]),
        ('finish', at('main_sumto', 'main') + [r'Value returned is %d\b' % sumto(3)]),
        ('next', at('main_last')),
        ('set variable table[1] = -300', []),
        ('print table', [val('{3,-300,-7,11}')]),
        ('next', []),
        ('print total', [val(total3)]),
        ('info registers', [r'CBL : 0x00', r'SSEG: 0x0010']),
        ('continue', [r'Program exited with code 9\.']),
    ]


class Target:
    def __init__(self, a, backend, log=None):
        cmd = [sys.executable, os.path.join(TOP, 'tools', 'pdsim51.py'), '-r', '0', '--once']
        if log:
            cmd += ['--log', log]
        env = dict(os.environ)
        if backend:
            cmd += ['--backend', backend]
            env['PYTHONPATH'] = HERE
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
        line = self.p.stdout.readline()             # printed when it listens
        m = re.search(r'127\.0\.0\.1:(\d+)', line)
        if not m:
            raise SystemExit('pdsim51.py did not start: %s%s' % (line, self.p.stdout.read()))
        self.port = m.group(1)
        self.exit_code = 'no exit code' not in line

    def end(self):
        if self.p.poll() is None:
            self.p.terminate()
        self.p.wait()
        self.p.stdout.close()


def sdcdb(a, port, **kw):
    return subprocess.Popen([a.sdcdb, '-mt51', '-port', port, '--directory=' + HERE, 'dbg'], cwd=a.build,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)


def run(a, cmds, backend=None):
    """-> the answers, one a command"""
    t = Target(a, backend)
    a.exit_code = t.exit_code
    p = sdcdb(a, t.port)
    try:
        out, _ = p.communicate('\n'.join(cmds) + '\nquit\n', timeout=a.timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        out, _ = p.communicate()
        out += '\n[timeout]'
    finally:
        t.end()
    parts = out.split('(sdcdb) ')[1:]
    # readline repeats the command in front of the answer
    parts = [x.split('\n', 1)[1] if x.startswith(c) and '\n' in x else x for x, c in zip(parts, cmds + ['quit'])]
    return parts + [''] * (len(cmds) - len(parts)), out


def check(steps, answers):
    bad = []
    for n, ((cmd, pats), ans) in enumerate(zip(steps, answers)):
        pos = 0
        for pat in pats:
            m = re.compile(pat).search(ans, pos)
            if not m:
                bad.append((n, cmd, pat, ans))
                break
            pos = m.end()
        if not pats and re.search(r'Undefined|not defined|No symbol|Error', ans):
            bad.append((n, cmd, '(no complaint)', ans))
    return bad


def show(bad):
    for n, cmd, pat, ans in bad[:5]:
        print('  step %d "%s"\n    expected %s\n    got      %s' % (n + 1, cmd, pat, ans.strip().replace('\n', '\n             ')))


def stop_test(a):
    """Ctrl-C while the program runs"""
    log = os.path.join(a.build, 'stop.log')
    t = Target(a, None, log)
    p = sdcdb(a, t.port, start_new_session=True)
    try:
        p.stdin.write('break main\nrun\nset variable table[0] = 1\ntbreak sumto\n')
        # SIM_EXIT is not reached: jump into the endless loop at the end of main
        p.stdin.write('continue\nfinish\ndelete 1\n.\nset mem rom 0x%x 0x80 0xfe\n.\ncontinue\n' % a.hang)
        p.stdin.flush()
        got = ''
        while got.count('Continuing.') < 2:
            c = p.stdout.readline()
            if not c:
                return 'sdcdb ended early: ' + got
            got += c
        end = time.time() + a.timeout               # the server has started the last run
        while [x for x in open(log) if x.startswith('> ')][-1] != '> run\n' and time.time() < end:
            time.sleep(0.01)
        os.kill(p.pid, signal.SIGINT)
        out, _ = p.communicate('where\nprint table[0]\nbreak main\nrun y\nquit\n', timeout=a.timeout)
    except subprocess.TimeoutExpired:
        return 'timeout'
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        t.end()
    for pat in (r'Program interrupted\.', r'#0  0x[0-9a-f]+ in main \(\)', r'= 1\n', r'Starting program', r'Breakpoint \d+, main'):
        m = re.search(pat, out)
        if not m:
            return 'no "%s" in: %s' % (pat, out)
        out = out[m.end():]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bin', default=os.path.join(TOP, '..', 'opt', 'sdcc', 'bin'))
    ap.add_argument('--sdcdb')
    ap.add_argument('--build', default=os.path.join(TOP, '..', 'build', 'sdcdb-test'))
    ap.add_argument('--backend')
    ap.add_argument('--timeout', type=float, default=300)
    ap.add_argument('-v', action='store_true', help='print the session')
    a = ap.parse_args()
    a.bin, a.build = os.path.abspath(a.bin), os.path.abspath(a.build)
    a.sdcdb = os.path.abspath(a.sdcdb) if a.sdcdb else os.path.join(a.bin, 'sdcdb')
    build(a)
    steps = session(a)
    cmds = [c for c, _ in steps]
    fails = 0

    def result(name, ok, text=''):
        nonlocal fails
        fails += not ok
        print('%s %s  %s' % ('PASS' if ok else 'FAIL', name, text))

    for name, be in ([('board', a.backend)] if a.backend else [('session', None), ('board', 'boardlike')]):
        answers, out = run(a, cmds, be)
        if not a.exit_code:                         # hardware: the end is seen, the code is not
            assert steps[-1][0] == 'continue' and 'exited with code' in steps[-1][1][0]
            steps[-1] = ('continue', [r'the program has ended: it jumps to itself at 0x'])
        if a.v:
            print(out)
        bad = check(steps, answers)
        result(name, not bad, '%d commands' % len(steps))
        show(bad)
        if name == 'session' and not bad:
            good = answers
    if not a.backend and not fails:
        # wrong expectations on the same answers: each has to be noticed
        wrong = [('print r', r'= +40\s', r'= 41\\s'), ('print p->sum', r'(\d+)\\s', lambda m: str(int(m[1]) + 1) + r'\s'),
                 ('where', r'0x0002', '0x0001'), ('finish', r'Value returned is', 'Value returned is not')]
        missed = []
        for cmd, old, new in wrong:
            k = [i for i, (c, p) in enumerate(steps) if c == cmd and any(re.search(old, x) for x in p)]
            if cmd == 'print r':
                k = [i for i, (c, p) in enumerate(steps) if c == cmd][:1]
                pats = [r'(?m)^\$\d+ = +%d\s*$' % (4 * 10 + 1)]
            else:
                pats = [re.sub(old, new, x, count=1) for x in steps[k[0]][1]]
            assert pats != steps[k[0]][1]
            bent = list(steps)
            bent[k[0]] = (cmd, pats)
            if [b[0] for b in check(bent, good)] != [k[0]]:
                missed.append(cmd)
        result('negative', not missed, '%d wrong expectations noticed' % (len(wrong) - len(missed)))
        a.hang = a_hang(a)
        why = stop_test(a)
        result('stop', why is None, why or 'Ctrl-C')
    return 1 if fails else 0


def a_hang(a):
    """address of the last statement that stores the exit code: overwritten with SJMP to itself"""
    n = marks()['main_last'][1] + 1
    for line in open(os.path.join(a.build, 'dbg.cdb')):
        m = re.match(r'L:C\$dbg\.c\$%d\$[^:]*:([0-9A-F]+)' % n, line)
        if m:
            return int(m.group(1), 16)
    raise SystemExit('no code for the SIM_EXIT line')


if __name__ == '__main__':
    sys.exit(main())
