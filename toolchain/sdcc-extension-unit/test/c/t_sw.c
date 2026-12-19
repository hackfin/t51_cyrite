/* Regressions from sw/COMPILER_ISSUES.md:
   #1 nested ?: with int constants and a float result (the int narrowed to
      _BitInt(8) by optimizeOpWidth had no float conversion: SDCCopt.c ICE,
      stock SDCC 4.4.0 too);
   #2 a call result (dpl, dph, b, a) used as operand of a multi-byte add:
      its A byte must be parked before the byte loop clobbers A. */
#include "t51test.h"
float sgn (float x) { return x > 0 ? 1 : x < 0 ? -1 : 0; }
uint32_t emac_buf (uint8_t k) { return 0xAE000000ul + 0x400 + (uint32_t) k * 1536; }
volatile uint8_t k3 = 3, k200 = 200;
void main (void)
{
  CHECK (sgn (2.5f) == 1.0f && sgn (-0.5f) == -1.0f && sgn (0.0f) == 0.0f);
  CHECK (emac_buf (k3) == 0xAE000000ul + 0x400 + 3ul * 1536);
  CHECK (emac_buf (k200) == 0xAE000000ul + 0x400 + 200ul * 1536);
  DONE ();
}
