#pragma codeseg BANK2
#include "dbg.h"

int work (struct rec *p, int n) __banked
{
  volatile int i, t;
  t = 0;                        /* @work_first */
  for (i = 0; i < n; i++)
    {
      p->hist[i] = mul (i + 4, 10);     /* @work_mul */
      t += p->hist[i];          /* @work_add */
    }
  p->count = n;                 /* @work_count */
  p->sum = t;
  return t;                     /* @work_ret */
}
