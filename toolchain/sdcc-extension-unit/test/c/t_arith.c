/* 8/16/32-bit arithmetic, signed and unsigned division (never DIV AB: the
   compiler calls __t51_divab), shifts, recursion on the external stack. */
#include "t51test.h"
volatile uint8_t u8a = 200, u8b = 7;
volatile int8_t s8a = -100, s8b = 7;
volatile uint16_t u16a = 60000u, u16b = 123;
volatile int16_t s16a = -30000, s16b = 77;
volatile uint32_t u32a = 4000000000ul, u32b = 65537ul;
volatile int32_t s32a = -2000000000l, s32b = 12345;
long fact (int n) { return n <= 1 ? 1 : n * fact (n - 1); }
int fib (int n) { return n < 2 ? n : fib (n - 1) + fib (n - 2); }
void main (void)
{
  CHECK (u8a / u8b == 28 && u8a % u8b == 4);
  CHECK (s8a / s8b == -14 && s8a % s8b == -2);
  CHECK (u16a / u16b == 487 && u16a % u16b == 99);
  CHECK (s16a / s16b == -389 && s16a % s16b == -47);
  CHECK (u32a / u32b == 61034ul && u32a % u32b == 4000000000ul - 61034ul * 65537ul);
  CHECK (s32a / s32b == -162008l && s32a % s32b == -2000000000l + 162008l * 12345l);
  CHECK ((uint8_t)(u8a * u8b) == (uint8_t)1400);
  CHECK ((uint16_t)(u16a * u16b) == (uint16_t)(60000ul * 123ul));
  CHECK (u32a * 3u == 12000000000ull % 4294967296ull);
  CHECK ((u32a >> 7) == 31250000ul && (u32b << 9) == 33554944ul);
  CHECK ((s32a >> 3) == -250000000l);
  CHECK (fact (12) == 479001600l);
  CHECK (fib (15) == 610);
  DONE ();
}
