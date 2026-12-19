#pragma codeseg BANK1
#include "dbg.h"

int mul (int v, int f) __banked
{
  volatile int r;
  r = v * f;                    /* @mul_first */
  r = r + 1;                    /* @mul_second */
  return r;                     /* @mul_ret */
}                               /* @mul_end */

int sumto (int n) __banked
{
  volatile int below = 0;       /* @sumto_first */
  volatile int mine = n;
  if (n > 0)
    below = sumto (n - 1);      /* @sumto_rec */
  return below + mine;            /* @sumto_ret */
}
