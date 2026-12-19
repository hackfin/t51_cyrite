/* Far data through 4-byte linear pointers (8086-style split: DSEG = lin >> 12,
   DPTR = lin & 0FFFh): byte walks across 4 KB and 64 KB boundaries, memcpy /
   strlen / memset over far data, struct copy between segments, statics mixed
   with far accesses (DSEG back to 0 for statics). */
#include "t51test.h"
#include <string.h>
struct rec { uint16_t a; uint32_t b; char s[9]; };
struct rec srec = { 0x1234, 0xdeadbeef, "segment" };
uint8_t stat[16];
static uint8_t *lin (uint32_t a) { return (uint8_t *) a; }

uint16_t sum (const uint8_t *p, uint16_t n) { uint16_t s = 0; while (n--) s += *p++; return s; }

void main (void)
{
  uint8_t *p;
  uint16_t i, s;
  struct rec *r1, *r2;

  /* walk 0x1FF80 .. 0x20080: crosses a 64 KB boundary and several 4 KB lines */
  p = lin (0x1FF80ul);
  for (i = 0; i < 0x100; i++) { p[i] = (uint8_t) (i * 7); stat[i & 15] = (uint8_t) i; }
  s = 0;
  for (i = 0; i < 0x100; i++) s += (uint8_t) (i * 7);
  CHECK (sum (p, 0x100) == s);
  CHECK (lin (0x20000ul)[0] == (uint8_t) (0x80 * 7));
  CHECK (stat[15] == 0xff);
  /* memset / memcpy / strlen across a 64 KB line in DDR (8 MB up) */
  memset (lin (0x80FFF0ul), 0x5a, 64);
  CHECK (lin (0x80FFF0ul)[63] == 0x5a && lin (0x810000ul)[0] == 0x5a);
  memcpy (lin (0x123FF8ul), lin (0x80FFF0ul), 32);
  CHECK (sum (lin (0x123FF8ul), 32) == 32 * 0x5a);
  strcpy ((char *) lin (0x2FFFCul), "far string over a line");
  CHECK (strlen ((char *) lin (0x2FFFCul)) == 22);
  CHECK (strcmp ((char *) lin (0x2FFFCul) + 4, "string over a line") == 0);
  /* struct copy: static (segment 0) -> far -> far */
  r1 = (struct rec *) lin (0x3FFF8ul);
  r2 = (struct rec *) lin (0x4F001ul);
  *r1 = srec;
  *r2 = *r1;
  CHECK (r2->a == 0x1234 && r2->b == 0xdeadbeef && strcmp (r2->s, "segment") == 0);
  r2->b += 1;
  srec = *r2;
  CHECK (srec.b == 0xdeadbef0 && stat[3] == 0xf3);
  DONE ();
}
