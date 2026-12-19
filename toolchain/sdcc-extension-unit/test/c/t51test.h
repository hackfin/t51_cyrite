/* t51test.h - minimal test harness for sdcc -mt51 programs run in t51sim_seg.py
   (simulator SFRs: 99h console out, FEh exit code, F9h clock mark, FAh irq ack,
   FBh/FCh timer period in clocks -> interrupt 1 at 000Bh). */
#ifndef T51TEST_H
#define T51TEST_H
#include <stdint.h>
__sfr __at (0x99) SIM_OUT;
__sfr __at (0xFE) SIM_EXIT;
__sfr __at (0xF9) SIM_MARK;
__sfr __at (0xFA) SIM_IRQACK;
__sfr __at (0xFB) SIM_TPERL;
__sfr __at (0xFC) SIM_TPERH;
__sfr __at (0xA8) IE;
__sfr __at (0xB1) DSEGL;
__sfr __at (0xB2) DSEGH;
__sfr __at (0xB5) SSEGL;
__sfr __at (0xB6) SSEGH;

static void t_puts (const char *s) { while (*s) SIM_OUT = *s++; }
static void t_hex (uint32_t v, int8_t n) { while (n--) { uint8_t d = (v >> (4 * n)) & 15; SIM_OUT = d < 10 ? '0' + d : 'a' + d - 10; } }
static int t_nfail;
#define CHECK(c) do { if (!(c)) { t_nfail++; t_puts ("FAIL line "); t_hex (__LINE__, 4); t_puts ("\n"); } } while (0)
#define DONE() do { t_puts (t_nfail ? "FAILED\n" : "PASS\n"); SIM_EXIT = t_nfail ? 1 : 0; for (;;); } while (0)
#endif
