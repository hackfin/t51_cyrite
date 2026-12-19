#!/usr/bin/env python3
"""run_test.py -- simulation witness of the powerdrive image: boot (UART log), DHCP from the peer, a telnet
session to port 23, then the calculator:  1+2*3 -> 7,  SQR(2) -> 1.414214,
10 FOR I=1 TO 3: PRINT I: NEXT I  + RUN -> 1 2 3.  Prints the simulated time of each step."""
import argparse, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import t51sys, t51fast, netpeer                             # noqa: E402

T51_HZ = 40625000


def write_hot(clk, placement, out, budget=11000):
    """banked functions by clocks per byte (with the I-cache fills) until `budget` bytes: tools/bankstub.py --hot"""
    import json, re
    mods = list(json.load(open(placement))['modules'].items())
    cand = []
    for n, c in clk.items():
        m = re.match(r'(.*)__bk(M(\d+))?$', n)
        if not m:
            continue
        own = [(mn, f[m[1]][1]) for k, (mn, f) in enumerate(mods) if m[1] in f and f[m[1]][0] and (not m[3] or int(m[3]) == k)]
        if len(own) == 1 and own[0][1]:
            cand.append((c / own[0][1], own[0][0], m[1], own[0][1]))
    with open(out, 'w') as f:
        f.write('# hot.txt -- banked functions placed in the zero-wait common area: module, label (make hot writes it)\n')
        for _, mn, fn, sz in sorted(cand, reverse=True):
            if sz <= budget:
                budget -= sz
                f.write('%s %s\n' % (mn, fn))


BOARD = (30, 4, 73)                       # T51 clocks at 40.6 MHz, measured 2026-12-19 (test/asm/lat.a51)


def lockstep(image, n, bdir):
    """the compiled simulator against the reference, every register after every instruction"""
    a, b = t51sys.Sys(image), t51fast.Fast(image, bdir)
    a.on_uart = b.on_uart = lambda c: None
    for k in range(n):
        a.check_irq()
        a.step()
        b.l.t51_step(b.h)
        ir, sf = b.regs()
        if a.pc != b.pc or a.clk != b.clk or bytes(a.iram) != ir or any(
                a.sfr[i] != sf[i] for i in range(0x80, 0x100)):
            d = ['%02X:%02X/%02X' % (i, a.sfr[i], sf[i]) for i in range(0x80, 0x100) if a.sfr[i] != sf[i]]
            print('LOCKSTEP differs at instruction %d: pc %X / %X clk %d / %d sfr %s' % (k, a.pc, b.pc, a.clk, b.clk, d))
            sys.exit(1)
    print('LOCKSTEP %d instructions equal (%d interrupts)' % (n, a.nirq))


def show_profile(s, mapfile, name, top):
    import bisect, re
    sy = sorted({(int(m[1], 16), m[2]) for m in (re.match(r'^\s*C:\s+([0-9A-F]{8})\s+(\S+)', l) for l in open(mapfile)) if m})
    sy = [(0, 'startup (clear / copy statics)')] + [(a, n) for a, n in sy if n.startswith('_') and (a < 0x8000 or a >= 0x18000)]
    keys, d = [a for a, _ in sy], {}
    for i, c in enumerate(s.profile()):
        if c:
            a = i if i < 0x8000 else (((i - 0x8000) >> 15) << 16) | 0x8000 | (i & 0x7FFF)
            n = sy[bisect.bisect_right(keys, a) - 1][1]
            d[n] = d.get(n, 0) + c
    t = sum(d.values())
    print('--- profile: %s, %d clocks' % (name, t))
    for n, c in sorted(d.items(), key=lambda x: -x[1])[:top]:
        print('  %5.1f %%  %s' % (100.0 * c / t, n))
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ihx', required=True)
    ap.add_argument('--map', default='')
    ap.add_argument('--max-s', type=float, default=20.0, help='simulated seconds limit')
    ap.add_argument('--uart-log', default=None)
    ap.add_argument('--ddr', type=int, default=0, help='T51 clocks per DDR transfer (each MOVX, each I-cache word); '
                    'default: as measured on the Arty -- read 30 (a fresh address), write 4, I-cache line fill 73')
    ap.add_argument('--ideal', action='store_true', help='no wait states, no I-cache misses, an infinitely fast UART')
    ap.add_argument('--profile', type=int, default=0, help='print the N functions with the most clocks, per phase')
    ap.add_argument('--hot-out', default=None, help='with --profile: write the list of functions for the common area')
    ap.add_argument('--placement', default='build/placement.json')
    ap.add_argument('--no-dhcp', action='store_true', help='no DHCP server: the static fallback')
    ap.add_argument('--py', action='store_true', help='the Python reference simulator (slow)')
    ap.add_argument('--lockstep', type=int, default=0, help='compare both simulators over N instructions, then stop')
    a = ap.parse_args()

    image, bdir = t51sys.load(a.ihx), os.path.dirname(os.path.abspath(a.ihx))
    if a.lockstep:
        return lockstep(image, a.lockstep, bdir)
    s = t51sys.Sys(image) if a.py else t51fast.Fast(image, bdir)
    if not a.py and not a.ideal:
        rd, wr, line = (a.ddr, a.ddr, 8 * a.ddr + 2) if a.ddr else BOARD
        s.timing(rd, wr, line, 1, 10 * 352)              # 10 bits of 352 clocks (board: PRE 22, divisor 1)
    uart = bytearray()
    s.on_uart = lambda c: uart.append(c)
    peer = netpeer.Peer(lambda f: s.emac.rxq.append(f))
    s.emac.on_tx = peer.rx
    peer.now = lambda: s.clk / T51_HZ
    scr = netpeer.Screen()
    wall0 = time.time()
    fed = [0]
    res = []

    def now():
        return s.clk / T51_HZ

    def run_until(cond, what, limit_s):
        end = s.clk + int(limit_s * T51_HZ)
        while s.clk < end:
            s.run_for(2000)
            peer.tick()
            if len(peer.rxbuf) > fed[0]:
                scr.feed(bytes(peer.rxbuf[fed[0]:]))
                fed[0] = len(peer.rxbuf)
            if cond():
                return True
        print('TIMEOUT waiting for %s at %.3f s' % (what, now()))
        print('--- uart ---\n' + uart.decode('latin-1'))
        print('--- telnet screen ---\n' + scr.text())
        print('--- peer log ---\n' + '\n'.join(peer.log[-20:]))
        return False

    def step(name, ok):
        res.append((name, ok))
        print('%-44s %s  sim %.3f s  wall %.0f s' % (name, 'PASS' if ok else 'FAIL', now(), time.time() - wall0))
        sys.stdout.flush()
        if not ok:
            report()
            sys.exit(1)

    def report():
        if a.uart_log:
            open(a.uart_log, 'wb').write(bytes(uart))

    def lcd_rows():
        return [l[4:28] for l in scr.text().split('\n')[4:8]] if scr.text() else []

    lat = {}

    def type_line(line, cond, what, limit=5):
        """type at the pace of the echo (as a person does): returns (ok, clocks from CR to the answer)"""
        for ch in line:
            n, c0 = len(peer.rxbuf), s.clk
            peer.send(ch)
            if not run_until(lambda: ch.encode() in peer.rxbuf[n:], 'the echo of %r' % ch, 5):
                return False
            lat.setdefault('echo', []).append(s.clk - c0)
        run_until(lambda: not peer.unacked, 'ack', 5)
        c0 = s.clk
        peer.send('\r\0')
        ok = run_until(cond, what, limit)
        lat[what] = s.clk - c0
        return ok

    def ms(c):
        return '%d clocks = %.2f ms' % (c, 1000.0 * c / T51_HZ)

    phase, hot = [None], {}

    def prof(name):
        if not a.profile or a.py:
            return
        if phase[0]:
            d = show_profile(s, a.map, phase[0], a.profile)
            if phase[0] != 'boot':
                for n, c in d.items():
                    hot[n] = hot.get(n, 0) + c
        phase[0] = name
        s.profile_on()

    try:
        prof('boot')
        step('boot banner on the UART', run_until(lambda: b'powerdrive T51' in uart, 'banner', 2))
        lat['banner'] = s.clk
        if a.no_dhcp:
            peer.dhcp_on = False
            peer.board_ip, peer.board_mac = peer.lease, bytes.fromhex('02004c380051')
            step('static 192.168.77.51', run_until(lambda: b'net: 192.168.77.51 (static)' in uart, 'static address', 12))
        else:
            step('DHCP lease 192.168.77.51', run_until(lambda: peer.dhcp_done and b'net: 192.168.77.51 (dhcp)' in uart, 'dhcp', 12))
        lat['dhcp'] = s.clk
        prof('connect')
        peer.connect()
        step('telnet: calculator screen (banner)',
             run_until(lambda: 'T51-52 BASIC' in scr.text() and 'PLAIN' in scr.text(), 'telnet banner', 5))
        lat['prompt'] = s.clk
        run_until(lambda: not peer.unacked and len(peer.rxbuf) == fed[0], 'quiet', 1)
        s.run_for(T51_HZ // 10)
        prof('typing and evaluating')
        step('1+2*3 -> 7', type_line('1+2*3', lambda: any(r.rstrip().endswith(' 7') for r in lcd_rows()), '7'))
        step('SQR(2) -> 1.414214', type_line('SQR(2)', lambda: any('1.414214' in r for r in lcd_rows()), 'sqr'))
        step('10 FOR I=1 TO 3: PRINT I: NEXT I (stored)',
             type_line('10 FOR I=1 TO 3: PRINT I: NEXT I', lambda: ' P  |' in (scr.text().split('\n')[2:3] or [''])[0], 'store'))

        def run_ok():
            return '1|2|3' in '|'.join(r.strip() for r in lcd_rows())
        step('RUN -> 1 2 3', type_line('RUN', run_ok, 'run'))
        import random
        rnd = random.Random(51)

        def rnd_ok():
            for k in range(30):
                x = '%d%s%d*%d' % (rnd.randint(1, 99), rnd.choice('+-'), rnd.randint(1, 99), rnd.randint(1, 99))
                if not type_line(x, lambda: any(r.split()[-1:] == [str(eval(x))] for r in lcd_rows()[-2:]), 'rnd'):
                    print('  %s = %d, the screen: %s' % (x, eval(x), [r.strip() for r in lcd_rows()]))
                    return False
            return True
        step('30 random integer expressions, exact', rnd_ok())

        def has(t):
            return lambda: any(t in r.split() for r in lcd_rows())
        for l in ('10 FOR I=1 TO 60', '20 NEXT I', '30 PRINT 4711'):
            type_line(l, lambda: not peer.unacked, 'store')
            s.run_for(T51_HZ // 10)
        peer.send('RUN\r\0')
        s.run_for(T51_HZ // 50)
        peer.send('123*4\r\0')                           # while the program runs: nothing may be lost
        step('keys typed while a program runs', run_until(has('4711'), 'the program', 10) and run_until(has('492'), '492', 5))
        for l in ('10 GOTO 10', '20', '30'):
            type_line(l, lambda: not peer.unacked, 'store')
            s.run_for(T51_HZ // 10)
        peer.send('RUN\r\0')
        s.run_for(T51_HZ // 5)
        peer.send('\x03')
        step('Ctrl-C ends an endless loop', run_until(lambda: 'BREAK' in scr.text(), 'BREAK', 5)
             and type_line('6*7', has('42'), 'after'))
        prof(None)
        if a.hot_out:
            write_hot(hot, a.placement, a.hot_out)
        ech = lat['echo']
        print('--- times (%s)' % ('ideal memory and UART' if a.ideal or a.py else
                                  'DDR %s, 4 KB I-cache, UART 115200' % ('transfer %d clocks' % a.ddr if a.ddr else 'read / write / line fill %d / %d / %d clocks, measured on the Arty' % BOARD)))
        for n, c, lim in (('reset -> UART banner', lat['banner'], None), ('reset -> address', lat['dhcp'], None),
                          ('reset -> telnet prompt', lat['prompt'], 5000), ('key -> echo, worst of %d' % len(ech), max(ech), 50),
                          ('key -> echo, mean', sum(ech) // len(ech), None), ('1+2*3 CR -> 7', lat['7'], 100),
                          ('SQR(2) CR -> result', lat['sqr'], None), ('RUN CR -> 1 2 3', lat['run'], None)):
            print('  %-28s %s%s' % (n, ms(c), '' if lim is None else '   target %d ms: %s' %
                                   (lim, 'met' if 1000.0 * c / T51_HZ < lim else 'MISSED')))
        if not a.py:
            print('  of %d clocks: %.1f %% I-cache fills (%d misses), %.1f %% DDR data (%d transfers); max SP %02Xh; resent %d' %
                  (s.clk, 100.0 * s.miss_clk / s.clk, s.misses, 100.0 * s.bus_clk / s.clk, s.bus, s.max_sp, peer.retrans))
    except t51sys.SimError as e:
        print('SIM ERROR', e, 'pc %X' % s.pc)
        report()
        sys.exit(2)
    report()
    if not a.py:                                   # task stacks: zeroed at power-up here, so the last nonzero byte is the high-water mark
        at, use = 0x10, []
        for n, sz in (('tcpip', 1536), ('calc', 1280), ('idle', 384), ('erx', 640)):
            used = max([i + 1 for i in range(sz) if s.xrd(at + i)] or [0])
            use.append('%s %d of %d' % (n, used, sz))
            at += sz
        print('--- task stacks used: ' + ', '.join(use))
    print('--- telnet screen ---\n' + scr.text())
    print('--- uart log ---\n' + uart.decode('latin-1').split('\x1b')[0].strip())
    if peer.bad_sums:
        print('FAIL: %d packets with a wrong checksum' % peer.bad_sums)
        sys.exit(2)
    print('ALL PASS')


if __name__ == '__main__':
    main()
