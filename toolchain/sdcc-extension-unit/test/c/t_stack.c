/* External stack {SSEG, P2:Ri}, 16-bit _spx / _bpx: recursion with local
   arrays, frames larger than a page, addresses of locals passed as linear
   pointers (SSEG * 4096 + offset), varargs, a reentrant call chain. */
#include "t51test.h"
#include <stdarg.h>
#include <string.h>
static uint16_t lsum (uint8_t *p, uint16_t n) { uint16_t s = 0; while (n--) s += *p++; return s; }
uint16_t rec (uint8_t d)
{
  uint8_t buf[40];
  uint8_t i;
  uint16_t s;
  for (i = 0; i < sizeof buf; i++) buf[i] = d + i;
  s = d ? rec (d - 1) : 0;
  return s + lsum (buf, sizeof buf);
}
uint32_t big (uint16_t k)
{
  uint8_t a[600];                       /* frame > 255 bytes: carry mode */
  uint16_t i;
  uint32_t s = 0;
  for (i = 0; i < sizeof a; i++) a[i] = (uint8_t) (i ^ k);
  for (i = 0; i < sizeof a; i++) s += a[i];
  return s + (k ? big (k - 1) : 0);
}
int vsum (int n, ...)
{
  va_list ap; int s = 0;
  va_start (ap, n);
  while (n--) s += va_arg (ap, int);
  va_end (ap);
  return s;
}
long mix (char c, int i, long l, char *p) { return c + i + l + (p ? *p : 0); }
void main (void)
{
  uint16_t e = 0; uint8_t d, i; uint32_t eb = 0; uint16_t k;
  char str[12];
  for (d = 0; d <= 20; d++) for (i = 0; i < 40; i++) e += (uint8_t) (d + i);
  CHECK (rec (20) == e);
  for (k = 0; k <= 3; k++) for (e = 0; e < 600; e++) eb += (uint8_t) (e ^ k);
  CHECK (big (3) == eb);
  CHECK (vsum (5, 1, 2, 3, 4, 5) == 15);
  strcpy (str, "xstack");
  CHECK (strlen (str) == 6 && mix ('a', 1000, 100000l, str + 1) == 'a' + 1000 + 100000l + 's');
  CHECK (SSEGL == 0x10 && SSEGH == 0);
  DONE ();
}
