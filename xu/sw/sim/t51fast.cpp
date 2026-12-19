// t51fast.cpp -- the compiled twin of t51sys.py (same ISA, clocks and device model), for the whole-image witness:
// about 100 times faster.  t51sys.py (over the toolchain's t51sim_seg.py) stays the reference; `run_test.py
// --lockstep N` runs both over N instructions and compares every register.  Built on demand by t51fast.py.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <deque>
#include <unordered_map>
#include <vector>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
enum { SP = 0x81, DPL = 0x82, DPH = 0x83, DPL1 = 0x84, DPH1 = 0x85, DPS = 0x86, XID = 0x8F, P2 = 0xA0, CBL = 0xA1,
       XIE = 0xA8, DSEG = 0xB1, DSEG1 = 0xB3, SSEG = 0xB5, PSW = 0xD0, ACC = 0xE0, XA0 = 0xE1, XOFL = 0xE5,
       XOFH = 0xE6, XCMD = 0xE7, B = 0xF0, XD0 = 0xF1 };
enum { BUSERR = 1, DIVAB = 2, RESERVED = 3, HOST = 4, BREAK = 5 };

struct Sim {
    u8 cn[256], ct[256];
    std::vector<u8> code;
    u8 iram[256] = {0}, sfr[256] = {0};
    std::vector<u8 *> pg;                              // data space: 64K pages of 4 KB (256 MB)
    u32 pc = 0;
    u64 clk = 0, ninsn = 0, nirq = 0;
    bool isr = false, pm = false, pinc = false;        // pinc: the last instruction was INC DPTR
    int err = 0; u32 erra = 0;
    u8 maxsp = 0;
    u32 udiv = 1;
    u64 cmp = ~0ull; u32 msip = 0;
    u8 ier = 0, lcr = 0;
    std::deque<u8> uin;
    std::vector<u8> uout;
    std::unordered_map<u32, u32> er;                   // EMAC registers
    u32 txc = 0, rxc = 0, est = 0;
    std::deque<std::vector<u8>> rxq, txq;
    u64 rxdrop = 0;
    std::vector<u64> prof;                             // clocks per code address (bank << 15 | a & 7FFF; common at 0)

    Sim() : pg(65536, nullptr) { sfr[SP] = 7; sfr[XID] = 0x51; sfr[0xA9] = 0x40;   // XMODE: MODEREQ as the loader sets it (load.json: t51), MODE 0
        memset(itag, 0, sizeof itag); }
    ~Sim() { for (auto p : pg) delete[] p; }
    // data space as xu (not included) maps it: segment register 0 from offset 4000h / 8000h is the windows
    // W0 / W1; linear segment * 4096 + offset below 4000h is the local RAM whatever the segment (abi_changes_hw.md),
    // the rest DDR at the linear address
    u8 local[16384] = {0};
    u32 dw = 0, ic = 0, ub = 0;                        // clocks: a bus read, 1 = the I-cache, a UART byte
    u32 ww = 0, lw = 0;                                // ... a bus write, an I-cache line fill
    u64 ufree = 0, nbus = 0, nmiss = 0;
    u32 itag[128]; u64 missclk = 0, busclk = 0;
    static u32 lin(u32 sg, u16 o) { return ((sg << 12) + o) & 0x0FFFFFFF; }
    u32 map(u32 sg, u16 o) {                           // DDR offset, or ~0 local, ~1 nothing there
        if (lin(sg, o) < 0x4000) return ~0u;
        if (sg) return lin(sg, o);
        u32 w = o & 0x8000 ? 0x94 : 0x91, b = sfr[w] | sfr[w + 1] << 8 | sfr[w + 2] << 16;
        if (!(sfr[0x97] >> (o >> 15) & 1)) return ~1u;
        return (o & 0x8000 ? (b << 15) + (o & 0x7FFF) : (b << 14) + (o & 0x3FFF)) & 0x0FFFFFFF;
    }
    void bus(int n) { nbus += n; busclk += (u64) n * dw; clk += (u64) n * dw; }
    void busw(int n) { nbus += n; busclk += (u64) n * ww; clk += (u64) n * ww; }
    u8 mrd(u32 sg, u16 o) { u32 a = map(sg, o); if (a == ~0u) return local[lin(sg, o)]; if (a == ~1u) return 0; bus(1); return xrd(a); }
    void mwr(u32 sg, u16 o, u8 v) { u32 a = map(sg, o); if (a == ~0u) local[lin(sg, o)] = v; else if (a != ~1u) { busw(1); xwr(a, v); } }
    void fetch(u16 a) {                                // direct-mapped, 128 lines of 32 bytes; a miss = 8 bus reads
        if (!(a & 0x8000)) return;
        u32 l = a >> 5 & 127, t = (u32) sfr[CBL] << 16 | (a & 0xF000) | 1;
        if (itag[l] != t) { itag[l] = t; nmiss++; clk += lw; missclk += lw; }
    }
    u8 xrd(u32 a) { a &= 0x0FFFFFFF; u8 *p = pg[a >> 12]; return p ? p[a & 4095] : 0; }
    void xwr(u32 a, u8 v) { a &= 0x0FFFFFFF; u8 *&p = pg[a >> 12]; if (!p) p = new u8[4096](); p[a & 4095] = v; }
    u32 x32(u32 a) { return xrd(a) | xrd(a + 1) << 8 | xrd(a + 2) << 16 | (u32) xrd(a + 3) << 24; }
    void w32(u32 a, u32 v) { for (int i = 0; i < 4; i++) xwr(a + i, v >> 8 * i); }
    void fail(int e, u32 a) { if (!err) { err = e; erra = a; } }
    static bool ddr(u32 a) { return (a >> 28) == 8 || (a >> 28) == 0xA; }
    u32 emr(u32 o) { auto i = er.find(o); return i == er.end() ? 0 : i->second; }

    // ---- the physical bus
    u32 prd(u32 a, int n) {
        if (ddr(a)) { u32 v = 0; for (int i = 0; i < n; i++) v |= (u32) xrd(a + i) << 8 * i; return v; }
        u32 o = a & 0xFFFF;
        switch (a >> 16) {
        case 0x0200: case 0x0201:
            if ((a >> 16) != 0x0200) break;
            return o == 0 ? msip : o == 0x4000 ? (u32) cmp : o == 0x4004 ? (u32) (cmp >> 32)
                 : o == 0xBFF8 ? (u32) clk : o == 0xBFFC ? (u32) (clk >> 32) : 0;
        case 0x1000:
            switch (o >> 2) {
            case 0: { if (lcr & 0x80 || uin.empty()) return 0; u8 c = uin.front(); uin.pop_front(); return c; }
            case 1: return ier;
            case 2: return uin.empty() ? 0xC1 : 0xC4;
            case 3: return lcr;
            case 5: return (clk >= ufree ? 0x60 : 0) | !uin.empty();
            }
            return 0;
        case 0x1001: case 0x1004: return 0;
        case 0x1003: return o == 0x1000 ? 0 : o == 0x1160 ? est : emr(o);
        }
        fail(BUSERR, a);
        return 0;
    }
    void pwr(u32 a, int n, u32 v) {
        if (ddr(a)) { for (int i = 0; i < n; i++) xwr(a + i, v >> 8 * i); return; }
        u32 o = a & 0xFFFF;
        switch (a >> 16) {
        case 0x0200:
            if (o == 0) msip = v & 1;
            else if (o == 0x4000) cmp = (cmp & ~0xFFFFFFFFull) | v;
            else if (o == 0x4004) cmp = (cmp & 0xFFFFFFFFull) | (u64) v << 32;
            return;
        case 0x1000:
            switch (o >> 2) {
            case 0: if (!(lcr & 0x80)) { uout.push_back(v); ufree = clk + (u64) ub * (udiv ? udiv : 1); } else udiv = v; break;
            case 1: if (!(lcr & 0x80)) ier = v; break;
            case 3: lcr = v;
            }
            return;
        case 0x1001: case 0x1004: return;
        case 0x1003: ewr(o, v); return;
        }
        fail(BUSERR, a);
    }
    // ---- the EMAC (DWC EQoS subset, LAYOUT 1: DMA channel 0 at 0x1100)
    void ewr(u32 o, u32 v) {
        if (o == 0x1000 && v & 1) { er.clear(); txc = rxc = est = 0; return; }
        if (o == 0x1160) { est &= ~v; return; }
        er[o] = v;
        if (o == 0x1114) txc = 0;
        if (o == 0x111C) rxc = 0;
        if (o == 0x1120) tx();
    }
    void tx() {
        if (!(emr(0x1104) & 1)) return;
        u32 n = emr(0x112C) + 1, base = emr(0x1114), tail = emr(0x1120);
        for (u32 d; (d = base + 16 * txc) != tail;) {
            u32 d3 = x32(d + 12);
            if (!(d3 >> 31)) break;
            u32 b = x32(d), ln = x32(d + 8) & 0x3FFF;
            std::vector<u8> f(ln);
            for (u32 i = 0; i < ln; i++) f[i] = xrd(b + i);
            w32(d + 12, d3 & 0x7FFFFFFF);
            txc = (txc + 1) % n;
            est |= 1 | 1 << 15;
            txq.push_back(f);
        }
    }
    void poll() {                                      // one queued frame into an owned RX descriptor
        while (!rxq.empty()) {
            if (!(emr(0x1108) & 1) || !(emr(0) & 1)) return;
            auto &f = rxq.front();
            u32 hi = emr(0x300), lo = emr(0x304);
            u8 da[6] = {(u8) lo, (u8) (lo >> 8), (u8) (lo >> 16), (u8) (lo >> 24), (u8) hi, (u8) (hi >> 8)};
            static const u8 bc[6] = {255, 255, 255, 255, 255, 255};
            if (memcmp(f.data(), bc, 6) && memcmp(f.data(), da, 6)) { rxq.pop_front(); rxdrop++; continue; }
            u32 n = emr(0x1130) + 1, d = emr(0x111C) + 16 * rxc;
            if (!(x32(d + 12) >> 31)) { est |= 1 << 7; return; }
            u32 b = x32(d);
            for (u32 i = 0; i < f.size(); i++) xwr(b + i, f[i]);
            w32(d + 12, 1u << 29 | 1u << 28 | (u32) f.size());
            rxc = (rxc + 1) % n;
            est |= 1 << 6 | 1 << 15;
            rxq.pop_front();
            return;
        }
    }
    void xcmd(u8 c) {
        u32 a = sfr[XA0] | sfr[XA0 + 1] << 8 | sfr[XA0 + 2] << 16 | (u32) sfr[XA0 + 3] << 24;
        if (c & 0x10) a += (u32) (int32_t) (int16_t) (sfr[XOFL] | sfr[XOFH] << 8);
        int n = 1 << (c & 3);
        if (a & (n - 1)) fail(BUSERR, a);
        if (c & 4) {
            u32 v = 0;
            for (int i = 0; i < n && i < 4; i++) v |= (u32) sfr[XD0 + i] << 8 * i;
            pwr(a, n, v);
        } else {
            u32 v = prd(a, n);
            if (c & 8 && n < 4 && v >> (8 * n - 1) & 1) v |= ~0u << 8 * n;
            for (int i = 0; i < 4; i++) sfr[XD0 + i] = v >> 8 * i;
        }
        if (c & 0x20) { a += n; for (int i = 0; i < 4; i++) sfr[XA0 + i] = a >> 8 * i; }
        clk += 4;
        if (ddr(a)) { if (c & 4) busw(1); else bus(1); }
    }
    // ---- the core
    u8 crd(u32 a) { a &= 0xFFFF; if (a & 0x8000) a += sfr[CBL] << 16; return a < code.size() ? code[a] : 0xFF; }
    void par() { sfr[PSW] = (sfr[PSW] & 0xFE) | (__builtin_popcount(sfr[ACC]) & 1); }
    void sa(u8 v) { sfr[ACC] = v; par(); }
    int cy() { return sfr[PSW] >> 7; }
    void scy(int c) { sfr[PSW] = (sfr[PSW] & 0x7F) | (c ? 0x80 : 0); }
    u8 rd(u8 a) { return a < 0x80 ? iram[a] : sfr[a]; }
    void wr(u8 a, u8 v) {
        if (a < 0x80) { iram[a] = v; return; }
        if (a == XCMD) { sfr[a] = v; xcmd(v); return; }
        if (a == 0xA9) { if (!(sfr[a] & 0x80)) sfr[a] = (sfr[a] & 0x40) | (v & 0x81); return; }   // XMODE: MODE, LOCK (abi.md section 0)
        if (a == XID) return;
        if (a == 0xFE) { fail(HOST, v); return; }
        if (a == DPS) v &= 1;
        sfr[a] = v;
        if (a == PSW || a == ACC) par();
    }
    u8 &r(int n) { return iram[(sfr[PSW] & 0x18) + n]; }
    static u8 ba(u8 b) { return b < 0x80 ? 0x20 + (b >> 3) : b & 0xF8; }
    int rb(u8 b) { return rd(ba(b)) >> (b & 7) & 1; }
    void wb(u8 b, int v) { u8 a = ba(b), x = rd(a), m = 1 << (b & 7); wr(a, v ? x | m : x & ~m); }
    void push(u8 v) { u8 s = ++sfr[SP]; iram[s] = v; if (s > maxsp) maxsp = s; }
    u8 pop() { return iram[sfr[SP]--]; }
    u16 dp() { return sfr[DPS] & 1 ? sfr[DPL1] | sfr[DPH1] << 8 : sfr[DPL] | sfr[DPH] << 8; }
    void sdp(u16 v) { int o = sfr[DPS] & 1 ? DPL1 : DPL; sfr[o] = v; sfr[o + 1] = v >> 8; }
    u32 seg(int s) { return sfr[s] | sfr[s + 1] << 8; }
    void alu(u8 v, int c, bool sub) {
        int a = sfr[ACC], t = sub ? a - v - c : a + v + c;
        int ac = sub ? (a & 15) - (v & 15) - c < 0 : (a & 15) + (v & 15) + c > 15;
        int ov = (sub ? (a ^ v) & (a ^ t) : (a ^ t) & (v ^ t)) & 0x80;
        sfr[PSW] = (sfr[PSW] & ~0xC4) | (t < 0 || t > 255 ? 0x80 : 0) | (ac ? 0x40 : 0) | (ov ? 4 : 0);
        sa(t);
    }
    void irq() {
        if (isr || !(sfr[XIE] & 0x80) || !(sfr[0xA9] & 1)) return;      // the XU drives int_trig in the t51 mode only
        int s = (clk >= cmp ? 2 : 0) | (!uin.empty() && ier & 1 ? 16 : 0) | (est & emr34 & 0x41 ? 1 : 0);
        s &= sfr[XIE];
        if (!s) return;
        isr = true; nirq++;
        push(pc); push(pc >> 8);
        pc = 3 + 8 * __builtin_ctz(s);
        clk += 3;
    }
    u32 emr34 = 0;
    u32 bp = ~0u;                                      // breakpoint: code address (bank << 16 | a); stops before it
    bool hit() { return pc == (bp & 0xFFFF) && (pc < 0x8000 || sfr[CBL] == bp >> 16); }
    void step() {
        u32 p = pc;
        u64 c0 = clk;
        u32 pi = p & 0x8000 ? (sfr[CBL] << 15) + 0x8000 + (p & 0x7FFF) : p;
        if (ic) fetch(p);
        u8 op = crd(p), f1 = crd(p + 1), f2 = crd(p + 2);
        int lo = op & 15, hi = op >> 4, n = 1;
        bool tk = false, mx = false;
        auto rel = [&](int len, u8 o) { tk = true; pc = (p + len + (int8_t) o) & 0xFFFF; };
        auto src = [&]() -> u8 { return lo == 4 ? (n = 2, f1) : lo == 5 ? (n = 2, rd(f1)) : lo < 8 ? iram[r(lo - 6)] : r(lo - 8); };
        if (lo == 1) {                                 // AJMP / ACALL
            if (op & 0x10) { push(p + 2); push((p + 2) >> 8); }
            pc = ((p + 2) & 0xF800) | (op >> 5) << 8 | f1; tk = true;
        } else if (lo >= 4 && !(op == 0x84 || op == 0xA4 || op == 0xA5 || op == 0xC4 || op == 0xD4 || op == 0xE4 || op == 0xF4 || op == 0x74 || op == 0x75 || op == 0x85)) {
            switch (hi) {
            case 0: case 1: {
                int d = hi ? -1 : 1;
                if (lo == 4) sa(sfr[ACC] + d);
                else if (lo == 5) { n = 2; wr(f1, rd(f1) + d); }
                else if (lo < 8) iram[r(lo - 6)] += d;
                else r(lo - 8) += d;
                break; }
            case 2: alu(src(), 0, false); break;
            case 3: { u8 v = src(); alu(v, cy(), false); break; }
            case 4: sa(sfr[ACC] | src()); break;
            case 5: sa(sfr[ACC] & src()); break;
            case 6: sa(sfr[ACC] ^ src()); break;
            case 7: n = 2; if (lo < 8) iram[r(lo - 6)] = f1; else r(lo - 8) = f1; break;
            case 8: n = 2; wr(f1, lo < 8 ? iram[r(lo - 6)] : r(lo - 8)); break;
            case 9: { u8 v = src(); alu(v, cy(), true); break; }
            case 10: { n = 2; u8 v = rd(f1);
                // MOV Rn,dir / MOV @Ri,dir directly behind INC DPTR read the data pointer that DPS does not select as 00h
                if (pinc && (sfr[DPS] & 1 ? f1 == DPL || f1 == DPH : f1 == DPL1 || f1 == DPH1)) v = 0;
                if (lo < 8) iram[r(lo - 6)] = v; else r(lo - 8) = v; break; }
            case 11: {
                n = 3;
                u8 x = lo < 6 ? sfr[ACC] : lo < 8 ? iram[r(lo - 6)] : r(lo - 8), y = lo == 5 ? rd(f1) : f1;
                scy(x < y);
                if (x != y) rel(3, f2);
                break; }
            case 12: {
                u8 a = sfr[ACC];
                if (lo == 5) { n = 2; u8 t = rd(f1); wr(f1, a); sa(t); }
                else { u8 &m = lo < 8 ? iram[r(lo - 6)] : r(lo - 8); u8 t = m; m = a; sa(t); }
                break; }
            case 13:
                if (lo == 5) { n = 3; u8 v = rd(f1) - 1; wr(f1, v); if (v) rel(3, f2); }
                else if (lo < 8) { u8 &m = iram[r(lo - 6)]; u8 t = m; m = (t & 0xF0) | (sfr[ACC] & 15); sa((sfr[ACC] & 0xF0) | (t & 15)); }
                else { n = 2; u8 v = --r(lo - 8); if (v) rel(2, f1); }
                break;
            case 14: sa(src()); break;
            case 15:
                if (lo == 5) { n = 2; wr(f1, sfr[ACC]); }
                else if (lo < 8) iram[r(lo - 6)] = sfr[ACC];
                else r(lo - 8) = sfr[ACC];
            }
        } else switch (op) {
            case 0x00: break;
            case 0x02: pc = f1 << 8 | f2; tk = true; break;
            case 0x12: push(p + 3); push((p + 3) >> 8); pc = f1 << 8 | f2; tk = true; break;
            case 0x22: case 0x32: { u8 h = pop(), l = pop(); pc = h << 8 | l; tk = true; if (op == 0x32) isr = false; break; }
            case 0x80: rel(2, f1); break;
            case 0x40: n = 2; if (cy()) rel(2, f1); break;
            case 0x50: n = 2; if (!cy()) rel(2, f1); break;
            case 0x60: n = 2; if (!sfr[ACC]) rel(2, f1); break;
            case 0x70: n = 2; if (sfr[ACC]) rel(2, f1); break;
            case 0x10: n = 3; if (rb(f1)) { wb(f1, 0); rel(3, f2); } break;
            case 0x20: n = 3; if (rb(f1)) rel(3, f2); break;
            case 0x30: n = 3; if (!rb(f1)) rel(3, f2); break;
            case 0x73: pc = (dp() + (int8_t) sfr[ACC]) & 0xFFFF; tk = true; break;
            case 0x03: { u8 a = sfr[ACC]; sa(a >> 1 | a << 7); break; }
            case 0x13: { u8 a = sfr[ACC]; int c = cy(); scy(a & 1); sa(a >> 1 | c << 7); break; }
            case 0x23: { u8 a = sfr[ACC]; sa(a << 1 | a >> 7); break; }
            case 0x33: { u8 a = sfr[ACC]; int c = cy(); scy(a >> 7); sa(a << 1 | c); break; }
            case 0x42: n = 2; wr(f1, rd(f1) | sfr[ACC]); break;
            case 0x52: n = 2; wr(f1, rd(f1) & sfr[ACC]); break;
            case 0x62: n = 2; wr(f1, rd(f1) ^ sfr[ACC]); break;
            case 0x43: n = 3; wr(f1, rd(f1) | f2); break;
            case 0x53: n = 3; wr(f1, rd(f1) & f2); break;
            case 0x63: n = 3; wr(f1, rd(f1) ^ f2); break;
            case 0x72: n = 2; scy(cy() | rb(f1)); break;
            case 0xA0: n = 2; scy(cy() | !rb(f1)); break;
            case 0x82: n = 2; scy(cy() & rb(f1)); break;
            case 0xB0: n = 2; scy(cy() & !rb(f1)); break;
            case 0x74: n = 2; sa(f1); break;
            case 0x75: n = 3; wr(f1, f2); break;
            case 0x83: sa(crd(p + 1 + sfr[ACC])); break;
            case 0x93: sa(crd(dp() + sfr[ACC])); break;
            case 0x84: fail(DIVAB, p); break;
            case 0xA5: fail(RESERVED, p); break;
            case 0xA4: { int t = sfr[ACC] * sfr[B]; sfr[B] = t >> 8; sfr[PSW] = (sfr[PSW] & ~0x84) | (t > 255 ? 4 : 0); sa(t); break; }
            case 0x85: n = 3; wr(f2, rd(f1)); break;
            case 0x90: n = 3; sdp(f1 << 8 | f2); break;
            case 0x92: n = 2; wb(f1, cy()); break;
            case 0xA2: n = 2; scy(rb(f1)); break;
            case 0xA3: sdp(dp() + 1); break;
            case 0xB2: n = 2; wb(f1, !rb(f1)); break;
            case 0xB3: scy(!cy()); break;
            case 0xC0: n = 2; push(rd(f1)); break;
            case 0xD0: { n = 2; u8 v = pop(); wr(f1, v); break; }
            case 0xC2: n = 2; wb(f1, 0); break;
            case 0xD2: n = 2; wb(f1, 1); break;
            case 0xC3: scy(0); break;
            case 0xD3: scy(1); break;
            case 0xC4: { u8 a = sfr[ACC]; sa(a << 4 | a >> 4); break; }
            case 0xD4: {
                int a = sfr[ACC], c = cy();
                if ((a & 15) > 9 || sfr[PSW] & 0x40) a += 6;
                if (a > 255) c = 1;
                if ((a >> 4 & 31) > 9 || c) a += 0x60;
                if (a > 255) c = 1;
                sa(a); scy(c); break; }
            case 0xE4: sa(0); break;
            case 0xF4: sa(~sfr[ACC]); break;
            case 0xE0: mx = true; sa(mrd(seg(sfr[DPS] & 1 ? DSEG1 : DSEG), dp())); break;
            case 0xF0: mx = true; mwr(seg(sfr[DPS] & 1 ? DSEG1 : DSEG), dp(), sfr[ACC]); break;
            case 0xE2: case 0xE3: mx = true; sa(mrd(seg(SSEG), sfr[P2] << 8 | r(op - 0xE2))); break;
            case 0xF2: case 0xF3: mx = true; mwr(seg(SSEG), sfr[P2] << 8 | r(op - 0xF2), sfr[ACC]); break;
            default: fail(RESERVED, p);
        }
        if (ic && n > 1 && ((p + n - 1) ^ p) & 0x20) fetch(p + n - 1);
        if (!tk) pc = (p + n) & 0xFFFF;
        clk += (tk ? ct : cn)[op] + (mx && pm);
        pm = mx;
        pinc = op == 0xA3;
        ninsn++;
        if (pi < prof.size()) prof[pi] += clk - c0;
    }
    int run(u64 clocks) {                              // ends early on a TX frame (the host answers it) or an error
        u64 end = clk + clocks;
        while (clk < end && !err && txq.empty()) { if (!rxq.empty()) poll(); emr34 = emr(0x1134); slice(end); }
        return err;
    }
    void slice(u64 end) {                              // the interrupt enable is sampled once per 64 instructions at most
        for (int i = 0; i < 64 && clk < end && !err && txq.empty(); i++) { irq(); step(); if (hit()) { err = BREAK; return; } }
    }
};

extern "C" {
Sim *t51_new(const u8 *code, u32 n, const u8 *cn, const u8 *ct) {
    Sim *s = new Sim; s->code.assign(code, code + n); memcpy(s->cn, cn, 256); memcpy(s->ct, ct, 256); return s;
}
void t51_free(Sim *s) { delete s; }
void t51_break(Sim *s, u32 a) { s->bp = a; }
int t51_run(Sim *s, u64 c) { if (s->err == BREAK) s->err = 0; return s->run(c); }
void t51_step(Sim *s) { s->emr34 = s->emr(0x1134); s->irq(); s->step(); }
void t51_poll(Sim *s) { s->poll(); }
u64 t51_get(Sim *s, int w) {
    switch (w) { case 0: return s->clk; case 1: return s->ninsn; case 2: return s->nirq; case 3: return s->pc;
                 case 4: return s->maxsp; case 5: return s->erra; case 6: return s->rxdrop; case 7: return s->est;
                 case 8: return s->nmiss; case 9: return s->missclk; case 10: return s->nbus; case 11: return s->busclk; }
    return 0;
}
void t51_regs(Sim *s, u8 *iram, u8 *sfr) { memcpy(iram, s->iram, 256); memcpy(sfr, s->sfr, 256); }
u32 t51_emac(Sim *s, u32 o) { return s->emr(o); }
u8 t51_xrd(Sim *s, u32 a) { return a < 0x4000 ? s->local[a] : s->xrd(a); }
void t51_timing(Sim *s, u32 dw, u32 ww, u32 lw, u32 ic, u32 ub) { s->dw = dw; s->ww = ww; s->lw = lw; s->ic = ic; s->ub = ub; }
void t51_uart_in(Sim *s, u8 c) { s->uin.push_back(c); }
u32 t51_uart_out(Sim *s, u8 *b, u32 max) {
    u32 n = s->uout.size() < max ? s->uout.size() : max;
    memcpy(b, s->uout.data(), n); s->uout.erase(s->uout.begin(), s->uout.begin() + n); return n;
}
void t51_rx(Sim *s, const u8 *f, u32 n) { s->rxq.emplace_back(f, f + n); }
int t51_tx(Sim *s, u8 *b) {
    if (s->txq.empty()) return -1;
    int n = s->txq.front().size(); memcpy(b, s->txq.front().data(), n); s->txq.pop_front(); return n;
}
void t51_prof(Sim *s, u32 n) { s->prof.assign(n, 0); }
void t51_prof_get(Sim *s, u64 *b) { memcpy(b, s->prof.data(), s->prof.size() * 8); }
}
