/* An interrupt that walks its own far data (loads DSEG) while main walks
   another far buffer: the handler saves DPS / DPTR1 / DSEG / DSEG1 / P2 and
   the compiler's scratch, so main's segment survives. */
#include "t51test.h"
volatile uint16_t ticks;
volatile uint32_t isr_sum;
void tick (void) __interrupt (1)
{
  uint8_t *q = (uint8_t *) (0x7FF00ul + (ticks & 0x7f));
  *q += 1;
  isr_sum += *q;
  ticks++;
  SIM_IRQACK = 0;
}
void main (void)
{
  uint8_t *p = (uint8_t *) 0x45000ul;
  uint16_t i, n;
  uint32_t s = 0, e = 0;
  for (i = 0; i < 2000; i++) p[i] = (uint8_t) i;
  SIM_TPERL = 0xdc; SIM_TPERH = 0x05;   /* an interrupt every 1500 clocks */
  IE = 0x82;
  for (n = 0; n < 4; n++)
    for (i = 0; i < 2000; i++) s += p[i];
  IE = 0;
  CHECK (ticks > 50);
  for (i = 0; i < 2000; i++) e += (uint8_t) i;
  CHECK (s == 4ul * e);
  DONE ();
}
