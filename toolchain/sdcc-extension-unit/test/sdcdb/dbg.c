#include "dbg.h"
__sfr __at (0xFE) SIM_EXIT;

struct rec gr;
long total = 100000;
int table[4] = { 3, 5, -7, 11 };
op_t op;

void main (void)
{
  int r;
  gr.tag = 0x5a;                /* @main_first */
  gr.self = &gr;
  op = mul;
  r = work (&gr, 3);            /* @main_work */
  total += r;                   /* @main_total */
  r = op (r, -2);               /* @main_op */
  total = total * r;            /* @main_lib */
  r = sumto (3);                /* @main_sumto */
  total += r;                   /* @main_last */
  SIM_EXIT = 9;
  for (;;);
}
