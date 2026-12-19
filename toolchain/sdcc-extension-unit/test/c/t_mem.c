/* memcpy (libt51 t51mem.c, two DPTRs with DSEG / DSEG1): n = 0, short copies
   across a 4 KB segment step, static <-> far, and a copy longer than F000h
   (chunked, segments moved by 0Fh).  DPS, DSEG, DSEG1 are 0 afterwards. */
#include "t51test.h"
#include <string.h>
__sfr __at (0x86) DPS;
__sfr __at (0xB3) DSEG1L;
__sfr __at (0xB4) DSEG1H;
#define FAR(a) ((uint8_t *)(a))
static uint8_t sb[300];
static uint8_t pat (uint32_t i) { return (uint8_t) (i * 7 + (i >> 8) + 3); }
void main (void)
{
  uint8_t *s = FAR (0x40FF0ul), *d = FAR (0x57FF7ul);
  uint32_t i, n;
  for (i = 0; i < 300; i++) s[i] = pat (i);
  CHECK (memcpy (d, s, 0) == d);
  CHECK (memcpy (d, s, 300) == d);
  for (i = 0; i < 300; i++) if (d[i] != pat (i)) { CHECK (0); break; }
  memcpy (sb, s + 1, 299);
  for (i = 0; i < 299; i++) if (sb[i] != pat (i + 1)) { CHECK (0); break; }
  memcpy (FAR (0x6FFFFul), sb, 2);
  CHECK (*FAR (0x6FFFFul) == pat (1) && *FAR (0x70000ul) == pat (2));
  CHECK (DPS == 0 && DSEGL == 0 && DSEGH == 0 && DSEG1L == 0 && DSEG1H == 0);
  /* long copy: F000h + 0123h bytes from 0x100F80 to 0x200F33 */
  n = 0xF123ul;
  s = FAR (0x100F80ul); d = FAR (0x200F33ul);
  s[0] = 0x5A; s[0xEFFF] = 0xA5; s[0xF000] = 0x3C; s[0xF122] = 0xC3; s[0xF123] = 0x77;
  d[0xF123] = 0x11;
  memcpy (d, s, (size_t) n);
  CHECK (d[0] == 0x5A && d[0xEFFF] == 0xA5 && d[0xF000] == 0x3C && d[0xF122] == 0xC3 && d[0xF123] == 0x11);
  DONE ();
}
